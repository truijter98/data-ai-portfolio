from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd

from store_insights import pos_data
from store_insights.analysis import FAST_MOVER_UNITS_PER_WEEK, MIN_ON_SHELF, SLOW_MOVER_WEEKS_OF_COVER, StoreView
from store_insights.forecast import SHARE_WEEKS, Panel, forecast_store, split_to_sku, store_model

LEAD_DAYS = 2
COVER_DAYS = 14
SERVICE_FACTOR = 1.65


def expected_demand(sku_weekly: np.ndarray, days: int = COVER_DAYS + LEAD_DAYS) -> np.ndarray:
    full, rest = divmod(days, 7)
    return sku_weekly[:, :full].sum(axis=1) + sku_weekly[:, full] * rest / 7


def order_quantities(expected: np.ndarray, stock: np.ndarray, on_order: np.ndarray, case: np.ndarray, units_per_week: np.ndarray, service_factor: float = SERVICE_FACTOR):
    fast = units_per_week >= FAST_MOVER_UNITS_PER_WEEK
    target = np.where(fast, expected + service_factor * np.sqrt(np.maximum(expected, 0)), MIN_ON_SHELF)
    need = target - stock - on_order
    return np.where(need > 0, np.ceil(need / case) * case, 0).astype(int), fast


def order_advice(con: sqlite3.Connection, p: Panel, store_id: str, use_fallback: bool = False) -> pd.DataFrame:
    view = StoreView(con, store_id)
    movers = view.movers().set_index("sku").reindex(p.skus)
    products = pd.read_sql_query("SELECT sku, case_size, purchase_price FROM dim_product", con).set_index("sku").reindex(p.skus)
    expected = expected_demand(forecast_store(p, store_id, use_fallback)["sku_units"].to_numpy())
    stock = movers.stock.to_numpy(dtype=float)
    qty, fast = order_quantities(expected, stock, np.zeros(len(p.skus)), products.case_size.to_numpy(), movers.units_per_week.to_numpy())
    cover = movers.weeks_of_cover.to_numpy()
    why = np.where(
        qty == 0,
        np.where((np.nan_to_num(cover, nan=99) > SLOW_MOVER_WEEKS_OF_COVER) & (stock > MIN_ON_SHELF), "Do not reorder: more than 12 weeks of stock", "Enough stock"),
        np.where(fast, "Expected sales exceed stock", f"Slow mover below the minimum of {MIN_ON_SHELF} on the shelf"),
    )
    return pd.DataFrame(
        {
            "sku": p.skus,
            "name": movers.name.to_numpy(),
            "category": movers.category.to_numpy(),
            "class": np.where(fast, "fast", "slow"),
            "stock": stock.astype(int),
            "expected_16_days": expected.round(0).astype(int),
            "order_units": qty,
            "order_cases": qty // products.case_size.to_numpy(),
            "order_value": (qty * products.purchase_price.to_numpy()).round(2),
            "why": why,
        }
    ).sort_values("order_value", ascending=False).reset_index(drop=True)


def replay(data: pos_data.StoreData, p: Panel, weeks: int = 26, service_factor: float = SERVICE_FACTOR, complete: bool = False) -> pd.DataFrame:
    n_store, n_days, n_sku = data.demand.shape
    assert list(data.stores.store_id) == p.stores and list(data.products.sku) == p.skus
    start = n_days - weeks * 7
    sold = data.daily.units.to_numpy().reshape(n_store, n_days, n_sku)
    stock_own = data.daily.stock_end.to_numpy().reshape(n_store, n_days, n_sku)
    case = data.products.case_size.to_numpy()
    purchase = data.products.purchase_price.to_numpy()
    retail = data.products.retail_price.to_numpy()
    forecasts = [store_model(p, p.n_weeks - weeks + w)["forecast"] for w in range(weeks)]
    rows = []
    for s in range(n_store):
        stock = stock_own[s, start - 1].astype(float)
        arrivals = np.zeros((weeks * 7 + LEAD_DAYS + 1, n_sku))
        lost = np.zeros(n_sku)
        stock_sum = np.zeros(n_sku)
        for d in range(weeks * 7):
            g = start + d
            stock = stock + arrivals[d]
            sales = np.minimum(data.demand[s, g], stock)
            lost += data.demand[s, g] - sales
            stock = stock - sales
            stock_sum += stock
            if d % 7 == 0:
                t = p.n_weeks - weeks + d // 7
                expected = expected_demand(split_to_sku(p, s, forecasts[d // 7][s], t))
                per_week = p.sku_units[s, :, t - SHARE_WEEKS : t].mean(axis=1)
                on_order = arrivals[d + 1 : d + LEAD_DAYS + 1].sum(axis=0)
                qty, _ = order_quantities(expected, stock, on_order, case, per_week, service_factor)
                arrivals[d + LEAD_DAYS] += qty if complete else np.where(data.order_lines[s, t], qty, 0)
        demand = data.demand[s, start:].sum(axis=0)
        lost_own = demand - sold[s, start:].sum(axis=0)
        rows.append(
            {
                "store_id": p.stores[s],
                "demand_units": int(demand.sum()),
                "lines_ordered_pct": round(float(100 * data.order_lines[s, -weeks:].mean()), 1),
                "lost_revenue_own": round(float((lost_own * retail).sum()), 2),
                "lost_revenue_advice": round(float((lost * retail).sum()), 2),
                "lost_pct_own": round(float(100 * lost_own.sum() / demand.sum()), 2),
                "lost_pct_advice": round(float(100 * lost.sum() / demand.sum()), 2),
                "stock_value_own": round(float((stock_own[s, start:].mean(axis=0) * purchase).sum()), 2),
                "stock_value_advice": round(float((stock_sum / (weeks * 7) * purchase).sum()), 2),
            }
        )
    return pd.DataFrame(rows).set_index("store_id")
