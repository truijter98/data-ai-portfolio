from __future__ import annotations

import sqlite3
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

HORIZON = 4
TEST_WEEKS = 52
LEVEL_WEEKS = 8
TREND_WEEKS = 26
MAX_TREND_PER_WEEK = 0.005
SHARE_WEEKS = 12
HOLIDAY_WEEKS = (51, 52, 1, 2)
FEATURES = ["lag1", "lag2", "lag3", "lag4", "last_year", "woy_sin", "woy_cos", "promo_target", "promo_recent", "horizon", "category"]


@dataclass
class Panel:
    stores: list
    categories: list
    skus: list
    sku_category: np.ndarray
    weeks: pd.DatetimeIndex
    n_weeks: int
    units: np.ndarray
    sku_units: np.ndarray
    promo: np.ndarray
    woy: np.ndarray


def load_panel(con: sqlite3.Connection, future_weeks: int = 8) -> Panel:
    weekly = pd.read_sql_query("SELECT store_id, week_start, sku, units FROM v_sales_weekly", con)
    products = pd.read_sql_query("SELECT sku, category FROM dim_product ORDER BY sku", con)
    stores = [r[0] for r in con.execute("SELECT store_id FROM dim_store ORDER BY store_id")]
    categories = list(dict.fromkeys(products.category))
    observed = sorted(weekly.week_start.unique())
    cube = weekly.pivot_table(index=["store_id", "sku"], columns="week_start", values="units", fill_value=0)
    cube = cube.reindex(index=pd.MultiIndex.from_product([stores, products.sku]), columns=observed, fill_value=0)
    sku_units = cube.to_numpy(dtype=float).reshape(len(stores), len(products), len(observed))
    sku_category = products.category.map({c: i for i, c in enumerate(categories)}).to_numpy()
    units = np.stack([sku_units[:, sku_category == c, :].sum(axis=1) for c in range(len(categories))], axis=1)
    weeks = pd.date_range(observed[0], periods=len(observed) + future_weeks, freq="W-MON")
    on = {(r[0], r[1]) for r in con.execute("SELECT category, week_start FROM dim_promo")}
    promo = np.array([[(c, w.strftime("%Y-%m-%d")) in on for w in weeks] for c in categories])
    return Panel(stores, categories, list(products.sku), sku_category, weeks, len(observed), units, sku_units, promo, weeks.isocalendar().week.to_numpy(int))


def seasonal_profile(p: Panel, t: int, exclude_store: int | None = None) -> np.ndarray:
    keep = np.ones(len(p.stores), dtype=bool)
    if exclude_store is not None:
        keep[exclude_store] = False
    base = np.where(p.promo[None, :, :t], np.nan, p.units[keep, :, :t])
    woy = p.woy[:t]
    profile = np.full((len(p.categories), 54), np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        relative = base / np.nanmean(base, axis=2, keepdims=True)
        for w in np.unique(woy):
            profile[:, w] = np.nanmean(relative[:, :, woy == w], axis=(0, 2))
    year = pd.DataFrame(profile[:, 1:53].T).interpolate(limit_direction="both").to_numpy().T
    profile[:, 1:53] = year / year.mean(axis=1, keepdims=True)
    profile[:, 53] = (profile[:, 52] + profile[:, 1]) / 2
    profile[:, 0] = profile[:, 1]
    return profile


def promo_uplift(p: Panel, t: int, profile: np.ndarray) -> np.ndarray:
    deseasonalised = p.units[:, :, :t] / profile[:, p.woy[:t]][None]
    deseasonalised = deseasonalised / deseasonalised.mean(axis=2, keepdims=True)
    uplift = np.ones(len(p.categories))
    for c in range(len(p.categories)):
        on = p.promo[c, :t]
        if on.any() and (~on).any():
            uplift[c] = deseasonalised[:, c, on].mean() / deseasonalised[:, c, ~on].mean()
    return uplift


def last_year(p: Panel, t: int, horizon: int = HORIZON) -> np.ndarray:
    return p.units[:, :, t - 52 : t - 52 + horizon]


def store_model(p: Panel, t: int, horizon: int = HORIZON, exclude_store: int | None = None, use_trend: bool = False) -> dict:
    profile = seasonal_profile(p, t, exclude_store)
    uplift = promo_uplift(p, t, profile)
    past = profile[:, p.woy[:t]] * np.where(p.promo[:, :t], uplift[:, None], 1.0)
    future_idx = np.arange(t, t + horizon)
    season_next = profile[:, p.woy[future_idx]]
    promo_next = np.where(p.promo[:, future_idx], uplift[:, None], 1.0)
    z = p.units[:, :, :t] / past[None]
    level = np.maximum(z[:, :, -LEVEL_WEEKS:].mean(axis=2), 1e-9)
    growth = np.zeros_like(level)
    if use_trend:
        x = np.arange(TREND_WEEKS) - (TREND_WEEKS - 1) / 2
        slope = (z[:, :, -TREND_WEEKS:] * x).sum(axis=2) / (x**2).sum()
        growth = np.clip(slope / level, -MAX_TREND_PER_WEEK, MAX_TREND_PER_WEEK)
    steps = np.arange(1, horizon + 1) + (LEVEL_WEEKS - 1) / 2
    trend_next = 1 + growth[:, :, None] * steps[None, None, :]
    return {
        "forecast": level[:, :, None] * trend_next * (season_next * promo_next)[None],
        "level": level,
        "trend_next": trend_next,
        "season_next": season_next,
        "season_last": profile[:, p.woy[t - horizon : t]],
        "promo_next": promo_next,
        "promo_last": np.where(p.promo[:, t - horizon : t], uplift[:, None], 1.0),
        "uplift": uplift,
    }


def _pooled_frame(p: Panel, origins, horizon: int = HORIZON, with_target: bool = True):
    n_store, n_cat, _ = p.units.shape
    cat = np.tile(np.arange(n_cat), n_store).astype(float)
    blocks, targets, scales = [], [], []
    for t in origins:
        scale = np.maximum(p.units[:, :, t - 8 : t].mean(axis=2), 1.0)
        lags = [(p.units[:, :, t - k] / scale).ravel() for k in (1, 2, 3, 4)]
        promo_recent = np.tile(p.promo[:, t - 8 : t].mean(axis=1), n_store)
        scale_ly = np.maximum(p.units[:, :, t - 60 : t - 52].mean(axis=2), 1.0) if t >= 60 else None
        for h in range(1, horizon + 1):
            j = t + h - 1
            ly = (p.units[:, :, j - 52] / scale_ly).ravel() if scale_ly is not None else np.full(n_store * n_cat, np.nan)
            angle = 2 * np.pi * p.woy[j] / 52
            n = n_store * n_cat
            blocks.append(np.column_stack([*lags, ly, np.full(n, np.sin(angle)), np.full(n, np.cos(angle)), np.tile(p.promo[:, j], n_store).astype(float), promo_recent, np.full(n, float(h)), cat]))
            scales.append(scale.ravel())
            if with_target:
                targets.append((p.units[:, :, j] / scale).ravel())
    X = np.vstack(blocks)
    return X, (np.concatenate(targets) if with_target else None), np.concatenate(scales)


def fit_pooled(p: Panel, t_end: int) -> HistGradientBoostingRegressor:
    X, y, _ = _pooled_frame(p, range(8, t_end - HORIZON + 1))
    model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, categorical_features=[FEATURES.index("category")], random_state=0)
    return model.fit(X, y)


def pooled_model(p: Panel, model: HistGradientBoostingRegressor, t: int, horizon: int = HORIZON) -> np.ndarray:
    X, _, scale = _pooled_frame(p, [t], horizon, with_target=False)
    pred = np.maximum(model.predict(X), 0) * scale
    return pred.reshape(horizon, len(p.stores), len(p.categories)).transpose(1, 2, 0)


def evaluate(p: Panel, retrain_every: int = 3, cold_start: bool = True) -> pd.DataFrame:
    origins = list(range(p.n_weeks - TEST_WEEKS, p.n_weeks, HORIZON))
    names = ["same_week_last_year", "store_model", "store_model_with_trend", "pooled_model"] + (["new_store"] if cold_start else [])
    abs_err = {n: np.zeros(len(p.stores)) for n in names}
    actual_sum = np.zeros(len(p.stores))
    model = None
    for i, t in enumerate(origins):
        if i % retrain_every == 0:
            model = fit_pooled(p, t)
        actual = p.units[:, :, t : t + HORIZON]
        actual_sum += actual.sum(axis=(1, 2))
        forecasts = {
            "same_week_last_year": last_year(p, t),
            "store_model": store_model(p, t)["forecast"],
            "store_model_with_trend": store_model(p, t, use_trend=True)["forecast"],
            "pooled_model": pooled_model(p, model, t),
        }
        for n, f in forecasts.items():
            abs_err[n] += np.abs(actual - f).sum(axis=(1, 2))
        if cold_start:
            for s in range(len(p.stores)):
                f = store_model(p, t, exclude_store=s)["forecast"][s]
                abs_err["new_store"][s] += np.abs(actual[s] - f).sum()
    scores = pd.DataFrame({n: abs_err[n] / actual_sum for n in names}, index=pd.Index(p.stores, name="store_id"))
    scores["fallback_to_last_year"] = scores.store_model > scores.same_week_last_year
    return scores.round(4)


def split_to_sku(p: Panel, store: int, category_forecast: np.ndarray, t: int) -> np.ndarray:
    recent = p.sku_units[store, :, t - SHARE_WEEKS : t].sum(axis=1)
    totals = np.array([recent[p.sku_category == c].sum() for c in range(len(p.categories))])
    counts = np.array([(p.sku_category == c).sum() for c in range(len(p.categories))])
    share = np.where(totals[p.sku_category] > 0, recent / np.maximum(totals[p.sku_category], 1e-9), 1 / counts[p.sku_category])
    return category_forecast[p.sku_category] * share[:, None]


def _reason(change: float, season: float, promo: float, level: float, week_numbers: np.ndarray) -> str:
    if abs(change) < 0.03:
        return "Stable: no clear change expected"
    effects = {k: v for k, v in {"season": season, "promo": promo, "level": level}.items() if v * change > 0}
    main = max(effects, key=lambda k: abs(effects[k]))
    if main == "promo":
        return "Promotion planned in this category" if promo > 0 else "The last weeks included a promotion that has ended"
    if main == "season":
        if any(w in HOLIDAY_WEEKS for w in week_numbers):
            return "Season and holidays: busier weeks towards Christmas" if season > 0 else "After the holidays: quieter weeks"
        return "Season: demand rises at this time of year" if season > 0 else "Season: demand falls at this time of year"
    return "The last weeks were below your usual level" if level > 0 else "The last weeks were above your usual level"


def forecast_store(p: Panel, store_id: str, use_fallback: bool = False) -> dict:
    s, t = p.stores.index(store_id), p.n_weeks
    m = store_model(p, t)
    category = last_year(p, t)[s] if use_fallback else m["forecast"][s]
    last = p.units[s, :, t - HORIZON : t]
    change = category.mean(axis=1) / np.maximum(last.mean(axis=1), 1e-9) - 1
    season = m["season_next"].mean(axis=1) / m["season_last"].mean(axis=1) - 1
    promo = m["promo_next"].mean(axis=1) / m["promo_last"].mean(axis=1) - 1
    level = (1 + change) / ((1 + season) * (1 + promo)) - 1
    weeks = p.weeks[t : t + HORIZON]
    reasons = pd.DataFrame(
        {
            "category": p.categories,
            "last_4_weeks": last.sum(axis=1).round(0),
            "next_4_weeks": category.sum(axis=1).round(0),
            "change_pct": (100 * change).round(1),
            "reason": [_reason(change[c], season[c], promo[c], level[c], p.woy[t : t + HORIZON]) for c in range(len(p.categories))],
        }
    ).sort_values("change_pct", key=np.abs, ascending=False)
    return {
        "weeks": weeks,
        "category_units": pd.DataFrame(category, index=p.categories, columns=weeks),
        "sku_units": pd.DataFrame(split_to_sku(p, s, category, t), index=p.skus, columns=weeks),
        "reasons": reasons.reset_index(drop=True),
        "method": "same week last year" if use_fallback else "store model with shared seasonal profile",
    }
