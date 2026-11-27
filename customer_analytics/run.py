from __future__ import annotations

from pathlib import Path

import pandas as pd

from customer_analytics import models as m
from customer_analytics.features import customer_economics, snapshot_features
from shared.customers import load

OUT = Path(__file__).parent / "output"


def analyse() -> dict:
    d = load()
    end = d.orders.date.max() + pd.Timedelta(days=1)
    eco = customer_economics(d)

    train = m.churn_training_set(d)
    evaluation = m.evaluate_churn(train)
    model, drivers = m.fit_churn(train)
    risk = m.score_current(d, model)

    features = snapshot_features(d, end)
    stores = features[(features.type != "hospital") & (features.orders_26w > 0)]
    segments, profile, seg_info = m.segment_stores(stores)
    gaps = m.assortment_gaps(d, segments)
    top_gaps = gaps.groupby("customer_id").head(3)
    pairs = m.basket_pairs(d)

    risk = risk.join(eco[["name", "net_margin", "otif"]], rsuffix="_52w")
    risk["value_at_risk"] = (risk.net_margin.clip(lower=0) * risk.churn_risk).round(0)
    call_list = risk.sort_values("value_at_risk", ascending=False).head(10)

    return {
        "data": d,
        "economics": eco,
        "churn_eval": evaluation,
        "churn_drivers": drivers,
        "risk": risk,
        "call_list": call_list,
        "segments": segments,
        "segment_profile": profile,
        "segment_info": seg_info,
        "assortment_gaps": top_gaps,
        "basket_pairs": pairs,
    }


def report(r: dict) -> str:
    eco, seg = r["economics"], r["segments"]
    d = r["data"]
    churned = d.customers.churned_on.notna()
    region = d.customers.assign(churned=churned).groupby("region").churned.mean()
    otif_region = d.orders.assign(otif=lambda x: x.on_time & x.in_full).groupby(d.orders.customer_id.map(d.customers.set_index("customer_id").region)).otif.mean()
    unprofitable = eco[eco.net_margin < 0]
    top_share = eco.net_margin.sort_values(ascending=False).cumsum() / eco.net_margin.sum()
    lines = [
        "# Customer analytics — PharmaDistrib (synthetic data)",
        "",
        f"{len(d.customers)} customers (drugstores, pharmacies, hospitals), {len(d.orders):,} orders, {len(d.lines):,} order lines over two years.",
        "",
        "## 1. Who leaves, and why",
        "",
        f"{int(churned.sum())} customers ({churned.mean():.0%}) stopped ordering. Churn by region versus delivery performance (OTIF):",
        "",
        pd.DataFrame({"churn_rate": region.round(2), "otif": otif_region.round(3)}).sort_values("churn_rate", ascending=False).to_markdown(),
        "",
        "Churn model (customer-grouped 5-fold CV, out-of-fold predictions, label = stops ordering within 13 weeks):",
        "",
        r["churn_eval"].to_markdown(),
        "",
        "Strongest drivers (standardised logistic regression coefficients):",
        "",
        r["churn_drivers"].head(8).round(2).rename("coefficient").to_markdown(),
        "",
        "## 2. Customers to call this week",
        "",
        r["call_list"][["name", "region", "churn_risk", "otif_8w", "order_trend", "net_margin", "value_at_risk"]].round(2).to_markdown(),
        "",
        "churn_risk = probability of stopping within 13 weeks · value_at_risk = last-12-month net margin × that probability.",
        "",
        "## 3. Store segments (k-means on assortment mix and ordering behaviour)",
        "",
        f"k = {r['segment_info']['k']} chosen by silhouette score {r['segment_info']['silhouette']}.",
        "",
        seg.segment_name.value_counts().rename("stores").to_markdown(),
        "",
        "## 4. Assortment opportunities per store",
        "",
        f"{r['assortment_gaps'].customer_id.nunique()} stores miss products that at least half of their segment peers buy. Top opportunities:",
        "",
        r["assortment_gaps"].groupby("customer_id").head(1).head(10).to_markdown(index=False),
        "",
        "## 5. Cost-to-serve",
        "",
        f"{len(unprofitable)} of {len(eco)} customers lose money after delivery, handling and rush-order costs (EUR {unprofitable.net_margin.sum():,.0f}). "
        f"The top 20% of customers generate {top_share.iloc[int(len(eco) * 0.2)]:.0%} of net margin.",
        "",
        "## 6. Products bought together",
        "",
        r["basket_pairs"].to_markdown(index=False),
    ]
    return "\n".join(lines) + "\n"


def main() -> dict:
    r = analyse()
    OUT.mkdir(exist_ok=True)
    r["risk"].to_csv(OUT / "churn_risk.csv")
    r["segments"].to_csv(OUT / "store_segments.csv")
    r["assortment_gaps"].to_csv(OUT / "assortment_opportunities.csv", index=False)
    r["economics"].to_csv(OUT / "customer_economics.csv")
    text = report(r)
    (OUT / "report.md").write_text(text, encoding="utf-8")
    print(text)
    return r


if __name__ == "__main__":
    main()
