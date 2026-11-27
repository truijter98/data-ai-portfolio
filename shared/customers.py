from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from shared import pharmadistrib

REGIONS = ["Antwerp", "Ghent", "Brussels", "Limburg", "West Flanders", "Flemish Brabant"]
REGION_SERVICE = {"Antwerp": 0.965, "Ghent": 0.955, "Brussels": 0.93, "Limburg": 0.95, "West Flanders": 0.90, "Flemish Brabant": 0.955}

ARCHETYPES = {
    "Beauty & derma": {"Dermatology": 5, "Vitamins": 2, "Allergy": 1.5, "Pain Relief": 1, "Cold & Flu": 1, "Gastro": 0.8},
    "Health & OTC": {"Pain Relief": 4, "Cold & Flu": 3.5, "Gastro": 2.5, "Allergy": 1.5, "Vitamins": 1, "Dermatology": 0.6},
    "Seasonal & wellness": {"Vitamins": 4.5, "Allergy": 3, "Cold & Flu": 3, "Dermatology": 1, "Pain Relief": 1, "Gastro": 0.8},
    "Hospital": {"Pain Relief": 5, "Gastro": 4, "Cold & Flu": 1, "Dermatology": 1, "Allergy": 0.5, "Vitamins": 0.3},
}

COST_PER_DELIVERY = 18.0
COST_PER_LINE = 0.9
COST_PER_RUSH = 25.0


@dataclass(frozen=True)
class CustomerData:
    customers: pd.DataFrame
    orders: pd.DataFrame
    lines: pd.DataFrame


def _customers(rng: np.random.Generator, n: int) -> pd.DataFrame:
    kind = rng.choice(["drugstore", "pharmacy", "hospital"], n, p=[0.6, 0.3, 0.1])
    arche = np.where(
        kind == "hospital",
        "Hospital",
        rng.choice(["Beauty & derma", "Health & OTC", "Seasonal & wellness"], n, p=[0.4, 0.35, 0.25]),
    )
    region = rng.choice(REGIONS, n, p=[0.25, 0.18, 0.17, 0.12, 0.13, 0.15])
    chain = np.where(kind == "drugstore", rng.choice(["Chain North", "Chain South", "Independent"], n, p=[0.35, 0.3, 0.35]), "Independent")
    size = np.where(kind == "hospital", rng.uniform(2.5, 5, n), rng.lognormal(0, 0.45, n))
    return pd.DataFrame(
        {
            "customer_id": [f"C{1000 + i}" for i in range(n)],
            "name": [f"{k.capitalize()} {r} {i:03d}" for i, (k, r) in enumerate(zip(kind, region))],
            "type": kind,
            "archetype": arche,
            "region": region,
            "chain": chain,
            "size": size.round(2),
            "orders_per_week": np.clip(rng.normal(1.6, 0.5, n) * np.where(kind == "hospital", 2.0, 1.0), 0.4, 5).round(2),
            "discount": np.round(rng.choice([0.0, 0.02, 0.04, 0.06], n, p=[0.4, 0.3, 0.2, 0.1]) + (chain != "Independent") * 0.02, 3),
            "price_sensitivity": rng.uniform(0, 1, n).round(2),
        }
    )


def _generate(n_customers: int = 180, weeks: int = 104, seed: int = 21) -> CustomerData:
    rng = np.random.default_rng(seed)
    ds = pharmadistrib.load()
    products = ds.products.set_index("sku")
    cust = _customers(rng, n_customers)
    start = pd.Timestamp("2024-01-01")
    week_starts = pd.date_range(start, periods=weeks, freq="W-MON")

    skus_by_cat = products.groupby("category").groups
    order_rows, line_rows = [], []
    churn_week = {}
    oid = 0
    for c in cust.itertuples():
        weights = ARCHETYPES[c.archetype]
        cats = list(weights)
        catp = rng.dirichlet([weights[k] * 4 for k in cats])
        sku_pref = {k: rng.permutation(list(skus_by_cat[k]))[: rng.integers(2, 6)] for k in cats}
        otif_p = REGION_SERVICE[c.region] - rng.uniform(0, 0.05)
        service_failures = 0.0
        hazard_base = 0.0004 + 0.0025 * c.price_sensitivity * (c.discount < 0.03)
        churned_at = None
        for w, ws in enumerate(week_starts):
            if churned_at is not None:
                break
            n_orders = rng.poisson(c.orders_per_week)
            for _ in range(n_orders):
                oid += 1
                day = ws + pd.Timedelta(days=int(rng.integers(0, 5)))
                rush = rng.random() < 0.06
                on_time = rng.random() < otif_p
                in_full = rng.random() < otif_p + 0.02
                if not (on_time and in_full):
                    service_failures += 1.6 / c.orders_per_week
                n_lines = max(1, int(rng.poisson(6 * c.size ** 0.5)))
                cat_draw = rng.choice(cats, n_lines, p=catp)
                value = 0.0
                for cat in cat_draw:
                    sku = rng.choice(sku_pref[cat])
                    p = products.loc[sku]
                    qty = int(max(1, rng.poisson(p.pack_size * 0.6 * c.size)))
                    price = round(p.unit_cost_eur * 1.11 * (1 - c.discount), 2)
                    line_rows.append((oid, sku, cat, qty, price, round(p.unit_cost_eur, 2)))
                    value += qty * price
                order_rows.append((oid, c.customer_id, day, rush, on_time, in_full, n_lines, round(value, 2)))
            service_failures *= 0.85
            hazard = hazard_base + 0.01 * max(0.0, service_failures - 1.6)
            if w > 20 and rng.random() < hazard:
                churned_at = w
        if churned_at is not None:
            churn_week[c.customer_id] = week_starts[churned_at]

    orders = pd.DataFrame(order_rows, columns=["order_id", "customer_id", "date", "rush", "on_time", "in_full", "lines", "value_eur"])
    lines = pd.DataFrame(line_rows, columns=["order_id", "sku", "category", "qty", "price_eur", "cost_eur"])
    cust["churned_on"] = cust.customer_id.map(churn_week)
    orders = _fade_before_churn(orders, churn_week, rng)
    lines = lines[lines.order_id.isin(orders.order_id)].reset_index(drop=True)
    return CustomerData(cust, orders.reset_index(drop=True), lines)


def _fade_before_churn(orders: pd.DataFrame, churn_week: dict, rng: np.random.Generator) -> pd.DataFrame:
    keep = np.ones(len(orders), dtype=bool)
    for cid, when in churn_week.items():
        idx = orders.index[(orders.customer_id == cid) & (orders.date >= when - pd.Timedelta(weeks=12))]
        weeks_left = ((when - orders.loc[idx, "date"]).dt.days / 7).clip(0, 12).to_numpy()
        keep[idx] = rng.random(len(idx)) < (0.25 + 0.75 * weeks_left / 12)
    return orders[keep]


@lru_cache(maxsize=2)
def load(n_customers: int = 180, weeks: int = 104, seed: int = 21) -> CustomerData:
    return _generate(n_customers, weeks, seed)


if __name__ == "__main__":
    d = load()
    print(d.customers.head(), d.orders.shape, d.lines.shape, d.customers.churned_on.notna().sum(), sep="\n")
