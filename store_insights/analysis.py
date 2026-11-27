from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path

import pandas as pd

SQL = Path(__file__).parent / "sql"
MIN_PEERS = 5
FAST_MOVER_UNITS_PER_WEEK = 3.0
SLOW_MOVER_WEEKS_OF_COVER = 12.0
MIN_ON_SHELF = 2


@lru_cache(maxsize=None)
def _query(name: str) -> str:
    return (SQL / f"{name}.sql").read_text(encoding="utf-8")


def latest_date(con: sqlite3.Connection) -> str:
    return con.execute("SELECT MAX(date) FROM fact_sales").fetchone()[0]


class StoreView:
    def __init__(self, con: sqlite3.Connection, store_id: str, period_end: str | None = None):
        self.con = con
        self.store_id = store_id
        self.period_end = period_end or latest_date(con)
        row = con.execute("SELECT name, type, archetype, region FROM dim_store WHERE store_id = ?", (store_id,)).fetchone()
        if row is None:
            raise KeyError(f"Unknown store {store_id}")
        self.name, self.type, self.archetype, self.region = row

    def _run(self, name: str, **extra) -> pd.DataFrame:
        params = {"store_id": self.store_id, "period_end": self.period_end, **extra}
        return pd.read_sql_query(_query(name), self.con, params=params)

    def categories(self) -> pd.DataFrame:
        own = self._run("period_vs_last_year")
        peers = self._run("peer_benchmark", min_peers=MIN_PEERS)
        return own.merge(peers, on="category", how="left")

    def headline(self) -> dict:
        c = self._run("period_vs_last_year")
        revenue, revenue_ly = c.revenue.sum(), c.revenue_ly.sum()
        margin, margin_ly = c.margin.sum(), c.margin_ly.sum()
        return {
            "revenue": round(float(revenue), 2),
            "revenue_ly": round(float(revenue_ly), 2),
            "revenue_growth_pct": round(float(100 * (revenue - revenue_ly) / revenue_ly), 1),
            "margin": round(float(margin), 2),
            "margin_pct": round(float(100 * margin / revenue), 1),
            "margin_pct_ly": round(float(100 * margin_ly / revenue_ly), 1),
            "units": int(c.units.sum()),
            "units_ly": int(c.units_ly.sum()),
        }

    def weekly_trend(self, weeks: int = 12) -> pd.DataFrame:
        return self._run("weekly_trend", window=f"-{weeks * 7} days")

    def movers(self) -> pd.DataFrame:
        m = self._run("movers")
        m["class"] = (m.units_per_week >= FAST_MOVER_UNITS_PER_WEEK).map({True: "fast", False: "slow"})
        return m

    def fast_movers(self, n: int = 5) -> pd.DataFrame:
        return self.movers().head(n)[["sku", "name", "category", "units_per_week", "revenue_12w", "margin_12w", "days_out_of_stock"]]

    def shelf_warmers(self, n: int = 5) -> pd.DataFrame:
        m = self.movers()
        stuck = m[(m.stock > MIN_ON_SHELF) & (m.weeks_of_cover.isna() | (m.weeks_of_cover > SLOW_MOVER_WEEKS_OF_COVER))]
        return stuck.sort_values("stock_value", ascending=False).head(n)[["sku", "name", "category", "units_per_week", "stock", "stock_value", "weeks_of_cover"]]

    def stock_position(self) -> dict:
        m = self.movers()
        value = float(m.stock_value.sum())
        weekly_cost = float((m.revenue_12w - m.margin_12w).sum() / 12)
        return {"stock_value": round(value, 2), "weeks_of_cover": round(value / weekly_cost, 1), "skus_out_of_stock": int((m.stock == 0).sum())}

    def daily(self, days: int = 84) -> pd.DataFrame:
        sql = """
            SELECT s.date, d.weekday, s.sku, s.units, s.revenue, s.stock_end
            FROM fact_sales s JOIN dim_date d USING (date)
            WHERE s.store_id = :store_id AND s.date > DATE(:period_end, :window) AND s.date <= :period_end
        """
        return pd.read_sql_query(sql, self.con, params={"store_id": self.store_id, "period_end": self.period_end, "window": f"-{days} days"}, parse_dates=["date"])

    def lost_sales(self, days: int = 84) -> pd.DataFrame:
        d = self.daily(days)
        d = d[d.weekday < 6]
        in_stock = d[d.stock_end > 0].groupby("sku").units.mean().rename("expected_per_day")
        out = d[d.stock_end == 0].merge(in_stock, on="sku", how="left")
        out["lost_units"] = (out.expected_per_day.fillna(0) - out.units).clip(lower=0)
        price = pd.read_sql_query("SELECT sku, name, category, retail_price FROM dim_product", self.con)
        lost = out.groupby("sku").agg(days_out_of_stock=("date", "size"), lost_units=("lost_units", "sum")).reset_index().merge(price, on="sku")
        lost["lost_revenue"] = (lost.lost_units * lost.retail_price).round(2)
        lost["lost_units"] = lost.lost_units.round(1)
        return lost.sort_values("lost_revenue", ascending=False)[["sku", "name", "category", "days_out_of_stock", "lost_units", "lost_revenue"]]

    def seasonal_pattern(self) -> pd.DataFrame:
        sql = """
            SELECT week_start, category, SUM(revenue) AS revenue
            FROM v_sales_weekly
            WHERE store_id = :store_id AND week_start > DATE(:period_end, '-364 days') AND week_start <= :period_end
            GROUP BY week_start, category
        """
        df = pd.read_sql_query(sql, self.con, params={"store_id": self.store_id, "period_end": self.period_end}, parse_dates=["week_start"])
        return df.pivot(index="week_start", columns="category", values="revenue")


def wallet_share(con: sqlite3.Connection) -> pd.DataFrame:
    sql = """
        SELECT f.store_id, st.name,
               ROUND(1.0 * SUM(CASE WHEN f.source = 'wholesaler' THEN f.units ELSE 0 END) / SUM(f.units), 3) AS share_via_wholesaler
        FROM fact_deliveries f JOIN dim_store st USING (store_id)
        GROUP BY f.store_id, st.name
        ORDER BY share_via_wholesaler
    """
    return pd.read_sql_query(sql, con)
