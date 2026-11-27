from __future__ import annotations

import pandas as pd

ABC_CUTS = (0.8, 0.95)
XYZ_CUTS = (0.25, 0.5)

POLICY = {
    "AX": ("99%", "Automatic replenishment, tight min-max, weekly review"),
    "AY": ("98%", "Forecast-driven, review safety stock monthly"),
    "AZ": ("95%", "Planner review every order, consider make-to-order or consignment"),
    "BX": ("97%", "Automatic replenishment"),
    "BY": ("96%", "Forecast-driven, standard review"),
    "BZ": ("93%", "Higher safety stock or longer review cycle"),
    "CX": ("95%", "Automatic, large order quantities to save handling"),
    "CY": ("93%", "Periodic review"),
    "CZ": ("90%", "Order on demand, consider delisting"),
}


def classify(sales: pd.DataFrame, products: pd.DataFrame, weeks: int = 52) -> pd.DataFrame:
    recent = sales[sales.week > sales.week.max() - pd.Timedelta(weeks=weeks)]
    stats = recent.groupby("sku").units.agg(units="sum", mean="mean", std="std")
    stats = stats.join(products.set_index("sku")[["name", "category", "unit_cost_eur"]])
    stats["value_eur"] = stats.units * stats.unit_cost_eur
    stats["cv"] = stats["std"] / stats["mean"]
    stats = stats.sort_values("value_eur", ascending=False)
    share = stats.value_eur.cumsum() / stats.value_eur.sum()
    stats["abc"] = pd.cut(share, [0, *ABC_CUTS, 1.0001], labels=list("ABC")).astype(str)
    stats["xyz"] = pd.cut(stats.cv, [-1, *XYZ_CUTS, 99], labels=list("XYZ")).astype(str)
    stats["segment"] = stats.abc + stats.xyz
    stats["service_level"] = stats.segment.map(lambda s: POLICY[s][0])
    stats["policy"] = stats.segment.map(lambda s: POLICY[s][1])
    return stats.reset_index()


def matrix(classified: pd.DataFrame, value: str = "count") -> pd.DataFrame:
    agg = "size" if value == "count" else "sum"
    col = "sku" if value == "count" else "value_eur"
    m = classified.pivot_table(index="abc", columns="xyz", values=col, aggfunc=agg, fill_value=0)
    return m.reindex(index=list("ABC"), columns=list("XYZ"), fill_value=0)
