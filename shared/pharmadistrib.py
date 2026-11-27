from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

SEED = 42

CATEGORIES = {
    "Cold & Flu": (420, 0.55, 3),
    "Allergy": (260, 0.60, 20),
    "Pain Relief": (510, 0.10, 6),
    "Vitamins": (330, 0.20, 2),
    "Dermatology": (180, 0.25, 28),
    "Gastro": (240, 0.08, 1),
}

SUPPLIERS = pd.DataFrame(
    [
        ("S01", "Northlake Pharma", "NL", 7, 0.97, 500),
        ("S02", "Brightwell Generics", "DE", 14, 0.92, 1000),
        ("S03", "Medora Labs", "FR", 10, 0.95, 250),
        ("S04", "Asterion Health", "IN", 42, 0.85, 5000),
        ("S05", "Valemont Care", "BE", 5, 0.98, 200),
    ],
    columns=["supplier_id", "name", "country", "lead_time_days", "on_time_rate", "min_order_value_eur"],
)


@dataclass(frozen=True)
class Dataset:
    products: pd.DataFrame
    suppliers: pd.DataFrame
    sales: pd.DataFrame
    inventory: pd.DataFrame
    quotes: pd.DataFrame


def _products(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    sku = 1000
    for category in CATEGORIES:
        for i in range(5):
            sku += 1
            supplier = SUPPLIERS.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
            rows.append(
                {
                    "sku": f"PD-{sku}",
                    "name": f"{category.split()[0]} product {chr(65 + i)}",
                    "category": category,
                    "gtin": _gtin(rng),
                    "supplier_id": supplier.supplier_id,
                    "unit_cost_eur": round(float(rng.uniform(1.2, 18.0)), 2),
                    "pack_size": int(rng.choice([10, 12, 20, 24, 50])),
                    "moq_units": int(rng.choice([100, 200, 500])),
                    "shelf_life_months": int(rng.choice([18, 24, 36])),
                    "storage": "2-8C" if rng.random() < 0.15 else "ambient",
                    "volume_factor": round(float(rng.uniform(0.5, 1.6)), 2),
                }
            )
    return pd.DataFrame(rows)


def _gtin(rng: np.random.Generator) -> str:
    digits = [5, 4, 0] + [int(d) for d in rng.integers(0, 10, 9)]
    total = sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits))
    return "".join(map(str, digits)) + str((10 - total % 10) % 10)


def _sales(rng: np.random.Generator, products: pd.DataFrame, weeks: int) -> pd.DataFrame:
    dates = pd.date_range("2023-01-02", periods=weeks, freq="W-MON")
    frames = []
    for p in products.itertuples():
        base, amp, peak = CATEGORIES[p.category]
        base *= p.volume_factor
        woy = dates.isocalendar().week.to_numpy()
        season = 1 + amp * np.cos(2 * np.pi * (woy - peak) / 52)
        trend = 1 + 0.0015 * np.arange(weeks)
        promo = rng.random(weeks) < 0.06
        noise = rng.normal(1, 0.12, weeks)
        units = np.maximum(0, base * season * trend * noise * np.where(promo, 1.45, 1.0)).round()
        frames.append(pd.DataFrame({"week": dates, "sku": p.sku, "units": units.astype(int), "promo": promo}))
    return pd.concat(frames, ignore_index=True)


def _inventory(rng: np.random.Generator, products: pd.DataFrame, sales: pd.DataFrame) -> pd.DataFrame:
    recent = sales[sales.week >= sales.week.max() - pd.Timedelta(weeks=7)].groupby("sku").units.mean()
    weeks_cover = rng.uniform(0.6, 6.0, len(products))
    on_hand = (recent.reindex(products.sku).to_numpy() * weeks_cover).round().astype(int)
    on_order = np.where(rng.random(len(products)) < 0.3, products.moq_units * 2, 0)
    return pd.DataFrame({"sku": products.sku, "on_hand": on_hand, "on_order": on_order})


def _quotes(rng: np.random.Generator, products: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for p in products.itertuples():
        for s in SUPPLIERS.sample(3, random_state=int(rng.integers(1e9))).itertuples():
            rows.append(
                {
                    "sku": p.sku,
                    "supplier_id": s.supplier_id,
                    "unit_price_eur": round(p.unit_cost_eur * float(rng.uniform(0.85, 1.20)), 2),
                    "lead_time_days": int(s.lead_time_days + rng.integers(-2, 5)),
                    "valid_until": "2027-03-31",
                }
            )
    return pd.DataFrame(rows)


def load(weeks: int = 156, seed: int = SEED) -> Dataset:
    rng = np.random.default_rng(seed)
    products = _products(rng)
    sales = _sales(rng, products, weeks)
    return Dataset(
        products=products,
        suppliers=SUPPLIERS.copy(),
        sales=sales,
        inventory=_inventory(rng, products, sales),
        quotes=_quotes(rng, products),
    )


if __name__ == "__main__":
    ds = load()
    print(ds.products.head(), ds.sales.tail(), ds.inventory.head(), sep="\n\n")
