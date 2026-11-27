from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from shared import pharmadistrib
from shared.customers import ARCHETYPES, REGIONS
from store_insights.formats import FORMATS

START = pd.Timestamp("2024-06-03")
WEEKS = 130
DAYS = WEEKS * 7
FUTURE_WEEKS = 8
LEAD_DAYS = 2
COVER_DAYS = 14
WHOLESALE_MARKUP = 1.11
RETAIL_MARKUP = 1.45
PROMO_DISCOUNT = 0.15
PROMO_UPLIFT = 1.35
HOLIDAY_WEEKS = {51: 1.25, 52: 1.15, 1: 0.80, 2: 0.88}
WEEKDAY_PROFILE = np.array([1.0, 0.95, 1.0, 1.05, 1.2, 1.4, 0.0])
STORE_ARCHETYPES = ["Beauty & derma", "Health & OTC", "Seasonal & wellness"]
STORE_WORDS = [
    "Harbour", "Park", "Station", "Market", "Riverside", "Old Town", "Cathedral", "Mill",
    "Bridge", "Garden", "Lighthouse", "Meadow", "Orchard", "Canal", "Square", "Hill",
    "Forest", "Dune", "Abbey", "Tower", "Windmill", "Quay", "Village", "Castle",
]


@dataclass(frozen=True)
class StoreData:
    stores: pd.DataFrame
    products: pd.DataFrame
    categories: list
    dates: pd.DatetimeIndex
    weeks: pd.DatetimeIndex
    promo: np.ndarray
    daily: pd.DataFrame
    deliveries: pd.DataFrame
    demand: np.ndarray
    order_lines: np.ndarray


def _products(rng: np.random.Generator) -> pd.DataFrame:
    p = pharmadistrib.load().products[["sku", "name", "category", "gtin", "unit_cost_eur"]].rename(columns={"gtin": "ean"})
    p["purchase_price"] = (p.unit_cost_eur * WHOLESALE_MARKUP).round(2)
    p["retail_price"] = (p.purchase_price * RETAIL_MARKUP).round(2)
    p["case_size"] = rng.choice([1, 3, 6], len(p), p=[0.3, 0.4, 0.3])
    return p.drop(columns="unit_cost_eur").reset_index(drop=True)


def _stores(rng: np.random.Generator) -> pd.DataFrame:
    n = len(STORE_WORDS)
    archetype = np.repeat(STORE_ARCHETYPES, n // len(STORE_ARCHETYPES))
    rng.shuffle(archetype)
    kind = rng.choice(["drugstore", "pharmacy"], n, p=[0.7, 0.3])
    return pd.DataFrame(
        {
            "store_id": [f"ST{i + 1:02d}" for i in range(n)],
            "name": [f"{w} {k.capitalize()}" for w, k in zip(STORE_WORDS, kind)],
            "type": kind,
            "archetype": archetype,
            "region": rng.choice(REGIONS, n),
            "size": rng.lognormal(0, 0.35, n).round(2),
            "trend_per_year": rng.normal(0.02, 0.06, n).round(3),
            "season_strength": rng.uniform(0.8, 1.2, n).round(2),
            "order_discipline": rng.uniform(0.75, 1.0, n).round(2),
            "wholesaler_share": rng.uniform(0.6, 1.0, n).round(2),
            "pos_system": rng.choice(["A", "B"], n),
        }
    )


def _promo(rng: np.random.Generator, n_categories: int) -> np.ndarray:
    on = np.zeros((n_categories, WEEKS + FUTURE_WEEKS), dtype=bool)
    for c in range(n_categories):
        w = int(rng.integers(2, 10))
        while w < on.shape[1]:
            on[c, w : w + 2] = True
            w += int(rng.integers(9, 15))
    return on


def _simulate_store(rng: np.random.Generator, rate: np.ndarray, case: np.ndarray, discipline: float, deals: np.ndarray):
    n_days, n_sku = rate.shape
    demand = rng.poisson(rate)
    sold = np.zeros((n_days, n_sku), dtype=int)
    stock_end = np.zeros((n_days, n_sku), dtype=int)
    arrivals = deals.copy()
    lines = np.zeros((n_days // 7, n_sku), dtype=bool)
    stock = np.ceil(rate[: COVER_DAYS + LEAD_DAYS].sum(axis=0) * 1.1).astype(int)
    for d in range(n_days):
        stock = stock + arrivals[d]
        sold[d] = np.minimum(demand[d], stock)
        stock = stock - sold[d]
        stock_end[d] = stock
        if d % 7 == 0:
            lines[d // 7] = rng.random(n_sku) < discipline
            avg = sold[max(0, d - 28) : d].mean(axis=0) if d else rate[:7].mean(axis=0)
            on_order = arrivals[d + 1 : d + LEAD_DAYS + 1].sum(axis=0)
            need = avg * (COVER_DAYS + LEAD_DAYS) * 1.1 - stock - on_order
            qty = np.where(need > 0, np.ceil(need / case) * case, 0).astype(int)
            qty = np.where(stock + on_order + qty <= 0, case, qty)
            arrivals[d + LEAD_DAYS] += np.where(lines[d // 7], qty, 0)
    return demand, sold, stock_end, arrivals[:n_days], lines


@lru_cache(maxsize=1)
def load(seed: int = 17) -> StoreData:
    rng = np.random.default_rng(seed)
    categories = list(pharmadistrib.CATEGORIES)
    products = _products(rng)
    stores = _stores(rng)
    promo = _promo(rng, len(categories))
    dates = pd.date_range(START, periods=DAYS)
    weeks = pd.date_range(START, periods=WEEKS + FUTURE_WEEKS, freq="W-MON")
    woy = dates.isocalendar().week.to_numpy(int)
    week_idx = np.arange(DAYS) // 7
    weekday = (WEEKDAY_PROFILE / WEEKDAY_PROFILE.sum() * 7)[dates.dayofweek.to_numpy()]
    holiday = np.array([HOLIDAY_WEEKS.get(w, 1.0) for w in woy])
    cat_of = products.category.map({c: i for i, c in enumerate(categories)}).to_numpy()
    amp = np.array([pharmadistrib.CATEGORIES[c][1] for c in categories])
    peak = np.array([pharmadistrib.CATEGORIES[c][2] for c in categories])
    wave = np.cos(2 * np.pi * (woy[None, :] - peak[:, None]) / 52)
    promo_day = promo[:, week_idx][cat_of].T
    case = products.case_size.to_numpy()
    retail = products.retail_price.to_numpy()
    purchase = products.purchase_price.to_numpy()

    frames, delivery_frames, demands, order_lines = [], [], [], []
    for s in stores.itertuples():
        weights = ARCHETYPES[s.archetype]
        mix = rng.dirichlet([weights[c] * 6 for c in categories])
        share = np.concatenate([rng.dirichlet(np.full((cat_of == c).sum(), 0.7)) for c in range(len(categories))])
        order = np.concatenate([np.flatnonzero(cat_of == c) for c in range(len(categories))])
        weekly_rate = np.zeros(len(products))
        weekly_rate[order] = 900 * s.size * mix[cat_of[order]] * share
        season = 1 + amp[:, None] * s.season_strength * wave
        trend = 1 + s.trend_per_year * np.arange(DAYS) / 365
        rate = (weekly_rate[None, :] / 7) * weekday[:, None] * season[cat_of].T * holiday[:, None] * trend[:, None]
        rate = rate * np.where(promo_day, PROMO_UPLIFT, 1.0)
        fading = int(rng.integers(len(products)))
        rate[-364:, fading] *= np.linspace(1, 0.1, 364)
        overbought = rng.choice(np.flatnonzero(weekly_rate < np.median(weekly_rate)), 2, replace=False)
        deals = np.zeros((DAYS + LEAD_DAYS + 1, len(products)), dtype=int)
        deals[DAYS - int(rng.integers(60, 180)), overbought] = np.maximum(12, np.ceil(weekly_rate[overbought] * 52)).astype(int)
        demand, sold, stock_end, arrivals, lines = _simulate_store(rng, rate, case, s.order_discipline, deals)
        price = retail[None, :] * np.where(promo_day, 1 - PROMO_DISCOUNT, 1.0)
        frames.append(
            pd.DataFrame(
                {
                    "store_id": s.store_id,
                    "date": np.repeat(dates, len(products)),
                    "sku": np.tile(products.sku.to_numpy(), DAYS),
                    "units": sold.ravel(),
                    "revenue": (sold * price).ravel().round(2),
                    "cost": (sold * purchase[None, :]).ravel().round(2),
                    "stock_end": stock_end.ravel(),
                    "on_promo": promo_day.ravel(),
                }
            )
        )
        d_idx, k_idx = np.nonzero(arrivals)
        delivery_frames.append(
            pd.DataFrame(
                {
                    "store_id": s.store_id,
                    "date": dates[d_idx],
                    "sku": products.sku.to_numpy()[k_idx],
                    "units": arrivals[d_idx, k_idx],
                    "source": np.where(rng.random(len(d_idx)) < s.wholesaler_share, "wholesaler", "other"),
                }
            )
        )
        demands.append(demand)
        order_lines.append(lines)

    return StoreData(
        stores=stores,
        products=products,
        categories=categories,
        dates=dates,
        weeks=weeks,
        promo=promo,
        daily=pd.concat(frames, ignore_index=True),
        deliveries=pd.concat(delivery_frames, ignore_index=True),
        demand=np.stack(demands),
        order_lines=np.stack(order_lines),
    )


def _with_mess(raw: pd.DataFrame, rng: np.random.Generator, store_index: int) -> pd.DataFrame:
    candidates = raw.index[raw.qty >= 2]
    picked = rng.choice(candidates, size=max(1, len(candidates) // 200), replace=False)
    unit = (raw.loc[picked, "amount"] / raw.loc[picked, "qty"]).round(2)
    raw.loc[picked, "qty"] += 1
    raw.loc[picked, "amount"] = (raw.loc[picked, "amount"] + unit).round(2)
    returns = raw.loc[picked].assign(qty=-1, amount=-unit)

    days = rng.choice(raw.date.unique(), 40)
    local = pd.DataFrame(
        {
            "date": days,
            "ean": ["2" + "".join(map(str, rng.integers(0, 10, 12))) for _ in days],
            "qty": rng.integers(1, 4, len(days)),
            "amount": rng.uniform(2, 30, len(days)).round(2),
            "stock": np.nan,
        }
    )
    parts = [raw, returns, local]
    if store_index % 8 == 0:
        week_start = pd.Timestamp(rng.choice(raw.date.unique()[:-7]))
        parts.append(raw[(raw.date >= week_start) & (raw.date < week_start + pd.Timedelta(days=7))])
    out = pd.concat(parts, ignore_index=True)
    if store_index == 6:
        out = out[out.date != raw.date.unique()[-200]]
    return out.sort_values(["date", "ean"], kind="stable").reset_index(drop=True)


def export_raw(data: StoreData, directory: Path, seed: int = 3) -> list[Path]:
    rng = np.random.default_rng(seed)
    directory.mkdir(parents=True, exist_ok=True)
    ean = data.products.set_index("sku").ean
    paths = []
    for i, store in enumerate(data.stores.itertuples()):
        d = data.daily[data.daily.store_id == store.store_id]
        raw = pd.DataFrame({"date": d.date.to_numpy(), "ean": d.sku.map(ean).to_numpy(), "qty": d.units.to_numpy(), "amount": d.revenue.to_numpy(), "stock": d.stock_end.to_numpy().astype(float)})
        raw = _with_mess(raw, rng, i)
        fmt = FORMATS[store.pos_system]
        raw.columns = list(fmt["columns"])
        path = directory / f"{store.store_id}_pos_export.csv"
        raw.to_csv(path, index=False, sep=fmt["sep"], decimal=fmt["decimal"], date_format=fmt["date_format"], float_format="%.2f")
        paths.append(path)
    return paths
