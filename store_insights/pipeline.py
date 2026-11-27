from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from store_insights import pos_data
from store_insights.formats import FORMATS

HERE = Path(__file__).parent
WORKDIR = HERE / "workdir"
COLUMNS = ["store_id", "date", "ean", "qty", "amount", "stock"]


@dataclass
class Cleaned:
    sales: pd.DataFrame
    rejects: pd.DataFrame
    alerts: pd.DataFrame
    checks: dict


def read_export(path: Path) -> pd.DataFrame:
    with path.open(encoding="utf-8") as f:
        header = f.readline()
    fmt = FORMATS["B"] if ";" in header else FORMATS["A"]
    df = pd.read_csv(path, sep=fmt["sep"], decimal=fmt["decimal"], dtype={"ean": str, "ean_code": str}).rename(columns=fmt["columns"])
    df["date"] = pd.to_datetime(df["date"], format=fmt["date_format"])
    df.insert(0, "store_id", path.stem.split("_")[0])
    return df[COLUMNS]


def ingest(bronze: Path) -> pd.DataFrame:
    return pd.concat([read_export(p) for p in sorted(bronze.glob("*_pos_export.csv"))], ignore_index=True)


def clean(raw: pd.DataFrame, products: pd.DataFrame, stores: pd.DataFrame, dates: pd.DatetimeIndex) -> Cleaned:
    deduplicated = raw.drop_duplicates()
    netted = deduplicated.groupby(["store_id", "date", "ean"], as_index=False).agg(qty=("qty", "sum"), amount=("amount", "sum"), stock=("stock", "max"))
    netted["amount"] = netted.amount.round(2)
    known = netted.ean.isin(products.ean)
    rejects = netted[~known].assign(reason="unknown EAN")[["store_id", "date", "ean", "qty", "amount", "reason"]]
    sales = netted[known].merge(products[["ean", "sku"]], on="ean").drop(columns="ean")

    delivered = sales[["store_id", "date"]].drop_duplicates()
    expected = pd.MultiIndex.from_product([stores.store_id, dates], names=["store_id", "date"]).to_frame(index=False)
    missing = expected.merge(delivered, how="left", indicator=True).query("_merge == 'left_only'")[["store_id", "date"]]
    alerts = missing.assign(alert="no export received for this day")

    checks = {
        "raw_rows": len(raw),
        "duplicate_rows_removed": len(raw) - len(deduplicated),
        "return_lines_netted": int((deduplicated.qty < 0).sum()),
        "rejected_rows": len(rejects),
        "missing_store_days": len(alerts),
        "amount_raw_deduplicated": round(float(deduplicated.amount.sum()), 2),
        "amount_clean_plus_rejects": round(float(sales.amount.sum() + rejects.amount.sum()), 2),
    }
    checks["reconciled"] = abs(checks["amount_raw_deduplicated"] - checks["amount_clean_plus_rejects"]) < 0.01
    return Cleaned(sales, rejects, alerts, checks)


def build_gold(data: pos_data.StoreData, cleaned: Cleaned, db_path: Path) -> Path:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.unlink(missing_ok=True)
    products = data.products
    cat = products.set_index("sku").category
    week_start = (data.dates - pd.to_timedelta(data.dates.dayofweek, unit="D")).strftime("%Y-%m-%d")
    dim_date = pd.DataFrame({"date": data.dates.strftime("%Y-%m-%d"), "week_start": week_start, "iso_week": data.dates.isocalendar().week.to_numpy(int), "weekday": data.dates.dayofweek})
    c_idx, w_idx = data.promo.nonzero()
    dim_promo = pd.DataFrame({"category": [data.categories[c] for c in c_idx], "week_start": data.weeks[w_idx].strftime("%Y-%m-%d")})

    fact = cleaned.sales.merge(products[["sku", "purchase_price"]], on="sku")
    fact["date"] = fact.date.dt.strftime("%Y-%m-%d")
    fact = fact.merge(dim_date[["date", "week_start"]], on="date")
    fact["category"] = fact.sku.map(cat)
    fact = fact.merge(dim_promo.assign(on_promo=1), on=["category", "week_start"], how="left")
    fact_sales = pd.DataFrame(
        {
            "store_id": fact.store_id,
            "date": fact.date,
            "sku": fact.sku,
            "units": fact.qty.astype(int),
            "revenue": fact.amount,
            "cost": (fact.qty * fact.purchase_price).round(2),
            "stock_end": fact.stock.astype("Int64"),
            "on_promo": fact.on_promo.fillna(0).astype(int),
        }
    )

    con = sqlite3.connect(db_path)
    con.executescript((HERE / "sql" / "schema.sql").read_text(encoding="utf-8"))
    data.stores[["store_id", "name", "type", "archetype", "region", "pos_system"]].to_sql("dim_store", con, if_exists="append", index=False)
    products[["sku", "ean", "name", "category", "case_size", "purchase_price", "retail_price"]].to_sql("dim_product", con, if_exists="append", index=False)
    dim_date.to_sql("dim_date", con, if_exists="append", index=False)
    dim_promo.to_sql("dim_promo", con, if_exists="append", index=False)
    fact_sales.to_sql("fact_sales", con, if_exists="append", index=False, chunksize=50_000)
    data.deliveries.assign(date=data.deliveries.date.dt.strftime("%Y-%m-%d")).to_sql("fact_deliveries", con, if_exists="append", index=False)
    cleaned.rejects.assign(date=cleaned.rejects.date.dt.strftime("%Y-%m-%d")).to_sql("load_rejects", con, if_exists="append", index=False)
    cleaned.alerts.assign(date=cleaned.alerts.date.dt.strftime("%Y-%m-%d")).to_sql("load_alerts", con, if_exists="append", index=False)
    con.execute("CREATE INDEX ix_sales_store_date ON fact_sales (store_id, date)")
    con.commit()
    con.close()
    return db_path


def run(workdir: Path = WORKDIR, force: bool = False) -> tuple[Path, dict]:
    db_path = workdir / "gold" / "store_insights.db"
    if db_path.exists() and not force:
        return db_path, {}
    data = pos_data.load()
    bronze = workdir / "bronze"
    pos_data.export_raw(data, bronze)
    cleaned = clean(ingest(bronze), data.products, data.stores, data.dates)
    build_gold(data, cleaned, db_path)
    return db_path, cleaned.checks


def connect(workdir: Path = WORKDIR) -> sqlite3.Connection:
    db_path, _ = run(workdir)
    return sqlite3.connect(db_path)


if __name__ == "__main__":
    path, checks = run(force=True)
    print(path)
    for k, v in checks.items():
        print(f"{k:28} {v}")
