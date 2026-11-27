from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, silhouette_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from customer_analytics.features import CATEGORIES, enriched_lines, snapshot_features
from shared.customers import CustomerData

NUMERIC = [
    "orders_26w", "revenue_26w", "lines_per_order", "otif_26w", "otif_8w", "rush_share", "orders_last_8w",
    "failures_8w", "days_since_last_order", "order_trend", "discount",
] + [f"share_{c}" for c in CATEGORIES]
CATEGORICAL = ["type", "region", "chain"]
HORIZON_WEEKS = 13


def churn_training_set(d: CustomerData, snapshots: int = 20) -> pd.DataFrame:
    lines = enriched_lines(d)
    start, end = d.orders.date.min() + pd.Timedelta(weeks=26), d.orders.date.max() - pd.Timedelta(weeks=HORIZON_WEEKS)
    frames = []
    for at in pd.date_range(start, end, periods=snapshots).normalize():
        f = snapshot_features(d, at, lines)
        churned = d.customers.set_index("customer_id").churned_on
        alive = churned.isna() | (churned > at)
        f = f[alive.reindex(f.index).to_numpy()]
        f["label"] = ((churned.reindex(f.index) > at) & (churned.reindex(f.index) <= at + pd.Timedelta(weeks=HORIZON_WEEKS))).astype(int)
        f["snapshot"] = at
        frames.append(f.reset_index())
    return pd.concat(frames, ignore_index=True)


def _preprocess():
    return ColumnTransformer(
        [("num", StandardScaler(), NUMERIC), ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL)],
        remainder="drop",
    )


def churn_models():
    return {
        "logistic_regression": make_pipeline(_preprocess(), LogisticRegression(max_iter=2000)),
        "gradient_boosting": make_pipeline(_preprocess(), HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, random_state=0)),
    }


def evaluate_churn(train: pd.DataFrame, folds: int = 5) -> pd.DataFrame:
    X, y, groups = train[NUMERIC + CATEGORICAL].fillna(0), train.label, train.customer_id
    rows = []
    for name, model in churn_models().items():
        oof = np.zeros(len(X))
        for tr, te in GroupKFold(folds).split(X, y, groups):
            oof[te] = model.fit(X.iloc[tr], y.iloc[tr]).predict_proba(X.iloc[te])[:, 1]
        top = np.argsort(-oof)[: len(oof) // 10]
        rows.append(
            {
                "model": name,
                "roc_auc": roc_auc_score(y, oof),
                "lift_top_10pct": y.iloc[top].mean() / y.mean(),
                "churners_in_top_10pct": y.iloc[top].sum() / y.sum(),
                "predicted_rate": oof.mean(),
                "actual_rate": y.mean(),
            }
        )
    rows.append({"model": "baseline: days since last order", "roc_auc": roc_auc_score(y, X.days_since_last_order.fillna(999))})
    return pd.DataFrame(rows).set_index("model").round(3)


def fit_churn(train: pd.DataFrame, name: str = "logistic_regression"):
    model = churn_models()[name]
    X, y = train[NUMERIC + CATEGORICAL].fillna(0), train.label
    model.fit(X, y)
    if name == "logistic_regression":
        names = model[0].get_feature_names_out()
        coefs = pd.Series(model[-1].coef_[0], index=[n.split("__", 1)[1] for n in names])
        return model, coefs.reindex(coefs.abs().sort_values(ascending=False).index)
    imp = permutation_importance(model, X, y, scoring="roc_auc", n_repeats=5, random_state=0)
    return model, pd.Series(imp.importances_mean, index=X.columns).sort_values(ascending=False)


def score_current(d: CustomerData, model) -> pd.DataFrame:
    at = d.orders.date.max() + pd.Timedelta(days=1)
    f = snapshot_features(d, at)
    active = d.customers.set_index("customer_id").churned_on.isna()
    f = f[active.reindex(f.index).to_numpy()]
    f["churn_risk"] = model.predict_proba(f[NUMERIC + CATEGORICAL].fillna(0))[:, 1]
    return f.sort_values("churn_risk", ascending=False)


def segment_stores(features: pd.DataFrame, k_range=range(3, 7), seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    cols = [f"share_{c}" for c in CATEGORIES] + ["lines_per_order", "orders_26w", "rush_share"]
    X = features[cols].fillna(0)
    Xs = StandardScaler().fit_transform(X)
    scores = {k: silhouette_score(Xs, KMeans(k, n_init=10, random_state=seed).fit_predict(Xs)) for k in k_range}
    k = max(scores, key=scores.get)
    labels = KMeans(k, n_init=10, random_state=seed).fit_predict(Xs)
    out = features.assign(segment=labels)
    profile = out.groupby("segment")[cols].mean()
    names = {}
    for s, row in profile.iterrows():
        top = row[[f"share_{c}" for c in CATEGORIES]].sort_values(ascending=False).index[:2]
        names[s] = " + ".join(t.replace("share_", "") for t in top)
    out["segment_name"] = out.segment.map(names)
    profile.index = profile.index.map(names)
    return out, profile, {"k": k, "silhouette": {kk: round(v, 3) for kk, v in scores.items()}}


def assortment_gaps(d: CustomerData, segments: pd.DataFrame, min_peer_share: float = 0.5, weeks: int = 26) -> pd.DataFrame:
    lines = enriched_lines(d)
    lines = lines[lines.date > lines.date.max() - pd.Timedelta(weeks=weeks)]
    buys = lines.groupby(["customer_id", "sku"]).revenue.sum().unstack(fill_value=0)
    rows = []
    for seg, members in segments.groupby("segment_name"):
        ids = [i for i in members.index if i in buys.index]
        peer = buys.loc[ids]
        penetration = (peer > 0).mean()
        typical = peer.where(peer > 0).median() / weeks
        candidates = penetration[penetration >= min_peer_share].index
        scale = (peer.sum(axis=1) / peer.sum(axis=1).median()).clip(0.3, 3)
        for cid in ids:
            missing = [s for s in candidates if buys.at[cid, s] == 0]
            for s in missing:
                rows.append({"customer_id": cid, "segment": seg, "sku": s, "peer_penetration": round(penetration[s], 2), "expected_weekly_revenue": round(typical[s] * scale[cid], 2)})
    gaps = pd.DataFrame(rows, columns=["customer_id", "segment", "sku", "peer_penetration", "expected_weekly_revenue"])
    return gaps.sort_values("expected_weekly_revenue", ascending=False)


def basket_pairs(d: CustomerData, min_support: float = 0.02, top: int = 10) -> pd.DataFrame:
    baskets = d.lines.groupby("order_id").sku.apply(lambda s: sorted(set(s)))
    n = len(baskets)
    item = pd.Series([s for b in baskets for s in b]).value_counts() / n
    pairs: dict[tuple[str, str], int] = {}
    for b in baskets:
        for i in range(len(b)):
            for j in range(i + 1, len(b)):
                pairs[(b[i], b[j])] = pairs.get((b[i], b[j]), 0) + 1
    rows = []
    for (a, b), cnt in pairs.items():
        support = cnt / n
        if support >= min_support:
            rows.append({"sku_a": a, "sku_b": b, "support": round(support, 3), "confidence_a_to_b": round(support / item[a], 3), "lift": round(support / (item[a] * item[b]), 2)})
    return pd.DataFrame(rows).sort_values("lift", ascending=False).head(top)
