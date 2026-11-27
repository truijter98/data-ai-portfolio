from __future__ import annotations

import numpy as np
import pandas as pd

from shared.customers import COST_PER_DELIVERY, COST_PER_LINE, COST_PER_RUSH, CustomerData

CATEGORIES = ["Cold & Flu", "Allergy", "Pain Relief", "Vitamins", "Dermatology", "Gastro"]


def enriched_lines(d: CustomerData) -> pd.DataFrame:
    l = d.lines.merge(d.orders[["order_id", "customer_id", "date"]], on="order_id")
    l["revenue"] = l.qty * l.price_eur
    l["margin"] = l.qty * (l.price_eur - l.cost_eur)
    return l


def snapshot_features(d: CustomerData, at: pd.Timestamp, lines: pd.DataFrame | None = None) -> pd.DataFrame:
    lines = enriched_lines(d) if lines is None else lines
    o = d.orders[d.orders.date < at]
    l = lines[lines.date < at]
    w26, w8, w16 = at - pd.Timedelta(weeks=26), at - pd.Timedelta(weeks=8), at - pd.Timedelta(weeks=16)
    o26 = o[o.date >= w26]
    g = o26.groupby("customer_id")
    f = pd.DataFrame(
        {
            "orders_26w": g.size(),
            "revenue_26w": g.value_eur.sum(),
            "lines_per_order": g.lines.mean(),
            "otif_26w": g.apply(lambda x: (x.on_time & x.in_full).mean(), include_groups=False),
            "rush_share": g.rush.mean(),
        }
    )
    f["orders_last_8w"] = o[o.date >= w8].groupby("customer_id").size()
    f["orders_prev_8w"] = o[(o.date >= w16) & (o.date < w8)].groupby("customer_id").size()
    f["otif_8w"] = o[o.date >= w8].groupby("customer_id").apply(lambda x: (x.on_time & x.in_full).mean(), include_groups=False)
    f["failures_8w"] = o[o.date >= w8].assign(fail=lambda x: ~(x.on_time & x.in_full)).groupby("customer_id").fail.sum()
    f["days_since_last_order"] = (at - o.groupby("customer_id").date.max()).dt.days
    f = f.reindex(d.customers.customer_id).fillna({"orders_26w": 0, "revenue_26w": 0, "orders_last_8w": 0, "orders_prev_8w": 0, "failures_8w": 0, "rush_share": 0})
    f["order_trend"] = (f.orders_last_8w + 1) / (f.orders_prev_8w + 1)
    mix = l[l.date >= w26].pivot_table(index="customer_id", columns="category", values="revenue", aggfunc="sum", fill_value=0)
    mix = mix.reindex(columns=CATEGORIES, fill_value=0)
    mix = mix.div(mix.sum(axis=1).replace(0, np.nan), axis=0)
    f = f.join(mix.add_prefix("share_"))
    c = d.customers.set_index("customer_id")
    f = f.join(c[["type", "region", "chain", "discount"]])
    return f


def customer_economics(d: CustomerData, lines: pd.DataFrame | None = None, weeks: int = 52) -> pd.DataFrame:
    lines = enriched_lines(d) if lines is None else lines
    end = d.orders.date.max()
    since = end - pd.Timedelta(weeks=weeks)
    o = d.orders[d.orders.date > since]
    l = lines[lines.date > since]
    eco = l.groupby("customer_id").agg(revenue=("revenue", "sum"), gross_margin=("margin", "sum"))
    og = o.groupby("customer_id")
    eco["orders"] = og.size()
    eco["lines"] = og.lines.sum()
    eco["rush_orders"] = og.rush.sum()
    eco["otif"] = og.apply(lambda x: (x.on_time & x.in_full).mean(), include_groups=False)
    eco["cost_to_serve"] = eco.orders * COST_PER_DELIVERY + eco.lines * COST_PER_LINE + eco.rush_orders * COST_PER_RUSH
    eco["net_margin"] = eco.gross_margin - eco.cost_to_serve
    eco["net_margin_pct"] = eco.net_margin / eco.revenue
    eco["avg_order_value"] = eco.revenue / eco.orders
    return eco.join(d.customers.set_index("customer_id")[["name", "type", "region", "chain", "archetype"]])
