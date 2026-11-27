from __future__ import annotations

import pandas as pd

MINUTES_PER_ORDER_LINE = 6.0
SECONDS_PER_CARTON = 20.0
HOURS_PER_SHIFT = 7.5


def inbound_workload(open_orders: pd.DataFrame, products: pd.DataFrame, start: str, days: int = 10) -> pd.DataFrame:
    po = open_orders.merge(products[["sku", "pack_size"]], on="sku")
    po["expected_date"] = pd.to_datetime(po["expected_date"])
    po["cartons"] = (po["qty"] / po["pack_size"]).round()
    calendar = pd.bdate_range(start, periods=days)
    daily = (
        po.groupby("expected_date")
        .agg(order_lines=("sku", "size"), cartons=("cartons", "sum"))
        .reindex(calendar, fill_value=0)
        .rename_axis("date")
        .reset_index()
    )
    minutes = daily.order_lines * MINUTES_PER_ORDER_LINE + daily.cartons * SECONDS_PER_CARTON / 60
    daily["receiving_hours"] = (minutes / 60).round(1)
    daily["fte_needed"] = (daily.receiving_hours / HOURS_PER_SHIFT).round(1)
    return daily


def open_orders_from(dataset, start: str) -> pd.DataFrame:
    rows = []
    lead = dataset.suppliers.set_index("supplier_id").lead_time_days
    for p, inv in zip(dataset.products.itertuples(), dataset.inventory.itertuples()):
        if inv.on_order > 0:
            due = pd.Timestamp(start) + pd.offsets.BDay(int(lead[p.supplier_id] % 9) + 1)
            rows.append({"sku": p.sku, "qty": inv.on_order, "expected_date": due})
    return pd.DataFrame(rows, columns=["sku", "qty", "expected_date"])
