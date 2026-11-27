from __future__ import annotations

import html
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from store_insights import narrative
from store_insights.advice import order_advice
from store_insights.analysis import MIN_PEERS, StoreView
from store_insights.forecast import HORIZON, Panel, forecast_store
from viz.dashboard import _div, _layout
from viz.style import BASELINE, BLUE, CONTEXT, DIVERGING, INK, INK_2

DOCS = Path(__file__).resolve().parent.parent / "docs"


def eur(v: float) -> str:
    return f"EUR {v:,.0f}"


def pct(v: float, digits: int = 1) -> str:
    return f"{v:+.{digits}f}%"


def day(d) -> str:
    d = pd.Timestamp(d)
    return f"{d.day} {d:%B %Y}"


def collect(con: sqlite3.Connection, p: Panel, store_id: str, wape: float | None = None, use_fallback: bool = False, replay_row: dict | None = None) -> dict:
    view = StoreView(con, store_id)
    head, cats, stock = view.headline(), view.categories(), view.stock_position()
    lost, warmers = view.lost_sales(), view.shelf_warmers(10)
    fc = forecast_store(p, store_id, use_fallback)
    adv = order_advice(con, p, store_id, use_fallback)
    year, season = view.weekly_trend(52), view.seasonal_pattern()
    prices = pd.read_sql_query("SELECT sku, retail_price FROM dim_product", con).set_index("sku").retail_price
    s, t = p.stores.index(store_id), p.n_weeks
    history = pd.Series(p.units[s, :, t - 12 : t].sum(axis=0), index=p.weeks[t - 12 : t])
    next_units = fc["category_units"].sum(axis=0)
    next_revenue = float((fc["sku_units"].sum(axis=1) * prices.reindex(fc["sku_units"].index)).sum())
    grow = cats.dropna(subset=["growth_pct"]).sort_values("growth_pct")
    top_reason = fc["reasons"].iloc[0]
    monthly = season.rolling(4).sum().dropna()
    ratio = (monthly.max() / monthly.min()).sort_values(ascending=False)
    best, worst = year.loc[year.revenue.idxmax()], year.loc[year.revenue.idxmin()]
    to_order = adv[adv.order_units > 0]
    last4, next4 = float(history.iloc[-HORIZON:].sum()), float(next_units.sum())

    facts = {
        "analysis": {
            "revenue": eur(head["revenue"]),
            "growth": pct(head["revenue_growth_pct"]),
            "best_category": grow.category.iloc[-1],
            "best_growth": pct(grow.growth_pct.iloc[-1]),
            "worst_category": grow.category.iloc[0],
            "worst_growth": pct(grow.growth_pct.iloc[0]),
            "skus_out": str(len(lost)),
            "window": "12 weeks",
            "lost_revenue": eur(lost.lost_revenue.sum()),
        },
        "forecast": {
            "units_next": f"{next4:,.0f}",
            "change": pct(100 * (next4 / last4 - 1)),
            "category": top_reason.category,
            "category_change": pct(top_reason.change_pct),
            "reason": top_reason.reason,
        },
        "advice": {
            "products_to_order": str(len(to_order)),
            "order_value": eur(to_order.order_value.sum()),
            "shelf_warmers": str(len(warmers)),
            "stock_limit": "12 weeks",
            "shelf_warmer_value": eur(warmers.stock_value.sum()),
        },
        "year": {
            "window": "52 weeks",
            "revenue_year": eur(year.revenue.sum()),
            "best_week": day(best.week_start),
            "best_week_revenue": eur(best.revenue),
            "worst_week": day(worst.week_start),
            "worst_week_revenue": eur(worst.revenue),
            "seasonal_category": ratio.index[0],
            "seasonal_ratio": f"{ratio.iloc[0]:.1f}",
        },
    }
    return {
        "view": view,
        "headline": head,
        "categories": cats,
        "stock": stock,
        "lost": lost,
        "warmers": warmers,
        "fast": view.fast_movers(),
        "trend": view.weekly_trend(12),
        "forecast": fc,
        "history_units": history,
        "next_units": next_units,
        "next_revenue": next_revenue,
        "wape": wape,
        "advice": adv,
        "year": year,
        "season": season,
        "facts": facts,
        "replay": replay_row,
    }


def _table(df: pd.DataFrame, columns: dict, formats: dict | None = None) -> str:
    formats = formats or {}
    numeric = {c for c in columns if pd.api.types.is_numeric_dtype(df[c])}
    head = "".join(f"<th class='{'num' if c in numeric else ''}'>{html.escape(label)}</th>" for c, label in columns.items())
    rows = []
    for _, r in df.iterrows():
        cells = []
        for c in columns:
            v = r[c]
            text = "–" if pd.isna(v) else (formats[c](v) if c in formats else str(v))
            cells.append(f"<td class='{'num' if c in numeric else ''}'>{html.escape(text)}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def _tile(label: str, value: str, note: str = "", tone: str = "") -> str:
    return f"<div class='tile'><div class='tile-label'>{html.escape(label)}</div><div class='tile-value'>{html.escape(value)}</div><div class='tile-note {tone}'>{html.escape(note)}</div></div>"


def _brief(title: str, text: str, source: str) -> str:
    return f"<div class='brief'><div class='brief-title'>{html.escape(title)}</div><p>{html.escape(text)}</p><div class='brief-source'>Text: {html.escape(source)}</div></div>"


def _fig_trend(trend: pd.DataFrame, height: int = 300) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=trend.week_start, y=trend.revenue_ly, name="Same weeks last year", line=dict(color=CONTEXT, width=2), hovertemplate="Week of %{x|%d %b}<br>EUR %{y:,.0f}<extra>Last year</extra>"))
    fig.add_trace(go.Scatter(x=trend.week_start, y=trend.revenue, name="This year", line=dict(color=BLUE, width=2), mode="lines+markers", marker=dict(size=6), hovertemplate="Week of %{x|%d %b}<br>EUR %{y:,.0f}<extra>This year</extra>"))
    _layout(fig, height)
    fig.update_yaxes(title="Revenue per week (EUR)", rangemode="tozero")
    return fig


def _fig_categories(cats: pd.DataFrame) -> go.Figure:
    c = cats.sort_values("growth_pct")
    fig = go.Figure()
    fig.add_trace(go.Bar(x=c.growth_pct, y=c.category, orientation="h", name="Your store", marker=dict(color=BLUE), text=[pct(v) for v in c.growth_pct], textposition="outside", cliponaxis=False, hovertemplate="%{y}<br>Your store %{x:+.1f}%<extra></extra>"))
    peers = c.dropna(subset=["peer_median_growth_pct"])
    if len(peers):
        fig.add_trace(go.Scatter(x=peers.peer_median_growth_pct, y=peers.category, mode="markers", name=f"Similar stores (median of {int(peers.peers.max())})", marker=dict(symbol="line-ns", size=18, line=dict(color=INK, width=3)), hovertemplate="%{y}<br>Similar stores %{x:+.1f}%<extra></extra>"))
    _layout(fig, 300)
    span = max(abs(c.growth_pct).max(), 5) * 1.35
    fig.update_xaxes(title="Revenue growth, last 2 weeks vs. last year (%)", range=[-span, span], zeroline=True, zerolinecolor=BASELINE)
    return fig


def _fig_forecast(d: dict) -> go.Figure:
    hist, nxt = d["history_units"], d["next_units"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=hist.index, y=hist.values, name="Sold", line=dict(color=CONTEXT, width=2), hovertemplate="Week of %{x|%d %b}<br>%{y:,.0f} units<extra>Sold</extra>"))
    if d["wape"]:
        lo, hi = nxt.values * (1 - d["wape"]), nxt.values * (1 + d["wape"])
        fig.add_trace(go.Scatter(x=list(nxt.index) + list(nxt.index[::-1]), y=list(hi) + list(lo[::-1]), fill="toself", fillcolor="rgba(37,125,224,0.15)", line=dict(width=0), mode="lines", name=f"Typical error (±{d['wape']:.0%})", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=nxt.index, y=nxt.values, name="Expected", mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=7), hovertemplate="Week of %{x|%d %b}<br>%{y:,.0f} units<extra>Expected</extra>"))
    _layout(fig, 300)
    fig.update_yaxes(title="Units per week", rangemode="tozero")
    return fig


def _fig_change(reasons: pd.DataFrame) -> go.Figure:
    r = reasons.sort_values("change_pct")
    fig = go.Figure(go.Bar(x=r.change_pct, y=r.category, orientation="h", marker=dict(color=[DIVERGING["neg"] if v >= 0 else DIVERGING["pos"] for v in r.change_pct]), text=[pct(v) for v in r.change_pct], textposition="outside", cliponaxis=False, customdata=r.reason, hovertemplate="%{y}: %{x:+.1f}%<br>%{customdata}<extra></extra>"))
    _layout(fig, 300)
    span = max(abs(r.change_pct).max(), 5) * 1.35
    fig.update_xaxes(title="Expected change, next 4 weeks vs. last 4 weeks (%)", range=[-span, span], zeroline=True, zerolinecolor=BASELINE)
    return fig


def _fig_season(season: pd.DataFrame) -> go.Figure:
    cats = list(season.columns)
    fig = make_subplots(rows=2, cols=3, subplot_titles=cats, shared_xaxes=True, vertical_spacing=0.16, horizontal_spacing=0.07)
    for i, c in enumerate(cats):
        index = 100 * season[c] / season[c].mean()
        fig.add_trace(go.Scatter(x=season.index, y=index, line=dict(color=BLUE, width=2), showlegend=False, hovertemplate=f"{c}<br>Week of %{{x|%d %b}}<br>Index %{{y:.0f}}<extra></extra>"), row=i // 3 + 1, col=i % 3 + 1)
        fig.add_hline(y=100, line=dict(color=BASELINE, width=1, dash="dot"), row=i // 3 + 1, col=i % 3 + 1)
    _layout(fig, 420)
    fig.update_xaxes(tickformat="%b", dtick="M3")
    fig.update_yaxes(rangemode="tozero")
    fig.update_annotations(font=dict(size=13, color=INK_2))
    return fig


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{store} · store report</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  body {{ margin: 0; background: #f9f9f9; color: #191919; font-family: Inter, -apple-system, "Segoe UI", sans-serif; }}
  header {{ background: #0e3d7e; color: white; padding: 28px 24px 22px; }}
  header .inner, nav, section, footer {{ max-width: 1100px; margin: 0 auto; }}
  h1 {{ font-size: 26px; margin: 0 0 4px; }}
  header p {{ margin: 0; opacity: .85; font-size: 14px; }}
  .badge {{ display: inline-block; margin-top: 10px; font-size: 12px; background: rgba(255,255,255,.16); padding: 3px 10px; border-radius: 999px; }}
  nav {{ padding: 14px 24px 0; display: flex; gap: 8px; flex-wrap: wrap; }}
  nav a {{ font-size: 14px; color: #191919; text-decoration: none; border: 1px solid #e0e0e0; background: white; padding: 6px 12px; border-radius: 999px; }}
  nav a:hover {{ border-color: #257de0; color: #257de0; }}
  section {{ padding: 22px 24px 6px; }}
  h2 {{ font-size: 20px; margin: 6px 0 2px; }}
  .layer {{ color: #666; font-size: 13px; margin: 0 0 12px; }}
  h3 {{ font-size: 15px; margin: 4px 4px 2px; }}
  .sub {{ color: #666; font-size: 12.5px; margin: 0 4px 6px; line-height: 1.4; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .card {{ background: white; border: 1px solid rgba(11,11,11,.10); border-radius: 12px; padding: 12px; min-width: 0; }}
  .wide {{ grid-column: 1 / -1; }}
  .tiles {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }}
  .tile {{ background: white; border: 1px solid rgba(11,11,11,.10); border-radius: 12px; padding: 12px 14px; }}
  .tile-label {{ color: #666; font-size: 12.5px; }}
  .tile-value {{ font-size: 24px; font-weight: 650; margin: 2px 0; }}
  .tile-note {{ font-size: 12.5px; color: #666; }}
  .tile-note.up {{ color: #006c10; }}
  .tile-note.down {{ color: #b3261e; }}
  .brief {{ background: #eef5fe; border: 1px solid #cce3fd; border-radius: 12px; padding: 12px 16px; margin-bottom: 16px; }}
  .brief-title {{ font-weight: 650; font-size: 14px; margin-bottom: 2px; }}
  .brief p {{ margin: 0; line-height: 1.5; font-size: 15px; }}
  .brief-source {{ color: #666; font-size: 11.5px; margin-top: 6px; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 13.5px; }}
  th {{ text-align: left; color: #666; font-weight: 500; border-bottom: 1px solid #c2c2c2; padding: 6px 8px; }}
  td {{ border-bottom: 1px solid #efefef; padding: 6px 8px; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  footer {{ padding: 20px 24px 32px; color: #666; font-size: 13px; line-height: 1.5; }}
  @media (max-width: 800px) {{ .grid {{ grid-template-columns: 1fr; }} .tiles {{ grid-template-columns: 1fr 1fr; }} }}
</style>
</head>
<body>
<header><div class="inner">
  <h1>{store}</h1>
  <p>Store report · {period} · {segment}</p>
  <span class="badge">Example report with synthetic data</span>
</div></header>
<nav><a href="#analysis">1 · Analysis</a><a href="#forecast">2 · Forecast</a><a href="#advice">3 · Order advice</a><a href="#year">Year overview</a></nav>

<section id="analysis">
  <h2>How is the store doing?</h2>
  <p class="layer">Layer 1 · analysis · calculated from your till and order data, no model involved</p>
  {brief_analysis}
  <div class="tiles">{tiles_analysis}</div>
  <div class="grid">
    <div class="card"><h3>Revenue per week</h3><p class="sub">Last 12 weeks against the same weeks last year</p>{fig_trend}</div>
    <div class="card"><h3>Growth per category</h3><p class="sub">Your store against similar stores. Other stores are only shown as a group of at least {min_peers}, never individually</p>{fig_categories}</div>
    <div class="card"><h3>Fast movers</h3><p class="sub">Most units sold in the last 12 weeks</p>{table_fast}</div>
    <div class="card"><h3>Empty shelves</h3><p class="sub">Estimated sales missed while a product was out of stock, last 12 weeks</p>{table_lost}</div>
  </div>
</section>

<section id="forecast">
  <h2>What can you expect?</h2>
  <p class="layer">Layer 2 · forecast · {method}</p>
  {brief_forecast}
  <div class="grid">
    <div class="card"><h3>Units per week</h3><p class="sub">Last 12 weeks sold and the next 4 weeks expected</p>{fig_forecast}</div>
    <div class="card"><h3>Expected change per category</h3><p class="sub">Next 4 weeks compared with the last 4 weeks</p>{fig_change}</div>
    <div class="card wide"><h3>Why</h3><p class="sub">The main reason behind each expected change</p>{table_reasons}</div>
  </div>
</section>

<section id="advice">
  <h2>What should you order?</h2>
  <p class="layer">Layer 3 · advice · fixed rules: expected sales for 16 days plus a safety margin, minus your stock, rounded up to whole cases</p>
  {brief_advice}
  <div class="tiles">{tiles_advice}</div>
  <div class="grid">
    <div class="card wide"><h3>Order advice</h3><p class="sub">The {n_advice} largest order lines by value</p>{table_advice}</div>
    <div class="card"><h3>Do not reorder</h3><p class="sub">More than 12 weeks of stock on the shelf</p>{table_warmers}</div>
    <div class="card"><h3>Had you followed this advice</h3><p class="sub">The last 26 weeks replayed with the same customer demand</p>{table_replay}</div>
  </div>
</section>

<section id="year">
  <h2>The year at a glance</h2>
  <p class="layer">Year overview · issued once a year</p>
  {brief_year}
  <div class="grid">
    <div class="card wide"><h3>Revenue per week</h3><p class="sub">Last 52 weeks against the year before</p>{fig_year}</div>
    <div class="card wide"><h3>Seasonal pattern per category</h3><p class="sub">Weekly revenue as an index, 100 = the category's average week</p>{fig_season}</div>
  </div>
</section>

<footer>
  How this report is made: the figures come from your own till and order data. Only the forecast uses a statistical model; the order advice is calculated with fixed rules.
  The short texts are written from the calculated figures, and every number in them is checked against the calculation before the report is issued.
  Your data is not shown to other stores.
</footer>
</body>
</html>
"""


def render(d: dict, writer=None) -> str:
    view, head, stock, facts = d["view"], d["headline"], d["stock"], d["facts"]
    briefs = {s: narrative.brief(s, facts[s], writer) for s in facts}
    end = pd.Timestamp(view.period_end)
    start = end - pd.Timedelta(days=13)
    adv = d["advice"]
    to_order = adv[adv.order_units > 0]
    margin_delta = head["margin_pct"] - head["margin_pct_ly"]
    tiles_analysis = "".join(
        [
            _tile("Revenue, last 2 weeks", eur(head["revenue"]), f"{pct(head['revenue_growth_pct'])} vs. last year", "up" if head["revenue_growth_pct"] >= 0 else "down"),
            _tile("Gross margin", f"{head['margin_pct']:.1f}%", f"{margin_delta:+.1f} points vs. last year", "up" if margin_delta >= 0 else "down"),
            _tile("Missed sales, 12 weeks", eur(d["lost"].lost_revenue.sum()), f"{len(d['lost'])} products were out of stock"),
            _tile("Stock value", eur(stock["stock_value"]), f"{stock['weeks_of_cover']:.1f} weeks of sales"),
        ]
    )
    tiles_advice = "".join(
        [
            _tile("Products to order", str(len(to_order)), f"of {len(adv)} in the assortment"),
            _tile("Order value", eur(to_order.order_value.sum()), "at purchase price"),
            _tile("Do not reorder", str(len(d["warmers"])), f"{eur(d['warmers'].stock_value.sum())} tied up"),
            _tile("Expected revenue, 4 weeks", eur(d["next_revenue"]), "at shelf prices"),
        ]
    )
    replay = d["replay"]
    if replay:
        table_replay = _table(
            pd.DataFrame(
                [
                    {"scenario": "Your own ordering", "missed": replay["lost_revenue_own"], "stock": replay["stock_value_own"]},
                    {"scenario": "This advice, for the lines you ordered", "missed": replay["lost_revenue_advice"], "stock": replay["stock_value_advice"]},
                    {"scenario": "This advice, complete every week", "missed": replay["lost_revenue_weekly"], "stock": replay["stock_value_weekly"]},
                ]
            ),
            {"scenario": "Scenario", "missed": "Missed sales", "stock": "Average stock"},
            {"missed": eur, "stock": eur},
        )
    else:
        table_replay = "<p class='sub'>Not available.</p>"
    return PAGE.format(
        store=html.escape(view.name),
        period=f"{start.day} to {day(end)}",
        segment=html.escape(f"{view.type.capitalize()} · {view.region}"),
        min_peers=MIN_PEERS,
        method=html.escape(d["forecast"]["method"]),
        brief_analysis=_brief("This period in brief", *briefs["analysis"]),
        brief_forecast=_brief("The coming weeks in brief", *briefs["forecast"]),
        brief_advice=_brief("This week's order in brief", *briefs["advice"]),
        brief_year=_brief("The year in brief", *briefs["year"]),
        tiles_analysis=tiles_analysis,
        tiles_advice=tiles_advice,
        fig_trend=_div(_fig_trend(d["trend"])),
        fig_categories=_div(_fig_categories(d["categories"])),
        table_fast=_table(d["fast"], {"name": "Product", "category": "Category", "units_per_week": "Units / week", "margin_12w": "Margin 12 wk"}, {"units_per_week": lambda v: f"{v:.0f}", "margin_12w": eur}),
        table_lost=_table(d["lost"].head(5), {"name": "Product", "days_out_of_stock": "Days empty", "lost_units": "Units missed", "lost_revenue": "Sales missed"}, {"lost_units": lambda v: f"{v:.0f}", "lost_revenue": eur}) if len(d["lost"]) else "<p class='sub'>No products were out of stock.</p>",
        fig_forecast=_div(_fig_forecast(d)),
        fig_change=_div(_fig_change(d["forecast"]["reasons"])),
        table_reasons=_table(d["forecast"]["reasons"], {"category": "Category", "last_4_weeks": "Last 4 weeks", "next_4_weeks": "Next 4 weeks", "change_pct": "Change", "reason": "Main reason"}, {"last_4_weeks": lambda v: f"{v:,.0f}", "next_4_weeks": lambda v: f"{v:,.0f}", "change_pct": pct}),
        n_advice=min(12, len(to_order)),
        table_advice=_table(to_order.head(12), {"name": "Product", "category": "Category", "stock": "In stock", "expected_16_days": "Expected, 16 days", "order_units": "Order", "order_cases": "Cases", "order_value": "Value", "why": "Why"}, {"order_value": eur}),
        table_warmers=_table(d["warmers"], {"name": "Product", "stock": "In stock", "weeks_of_cover": "Weeks of stock", "stock_value": "Value"}, {"weeks_of_cover": lambda v: f"{v:.0f}", "stock_value": eur}) if len(d["warmers"]) else "<p class='sub'>Nothing to flag.</p>",
        table_replay=table_replay,
        fig_year=_div(_fig_trend(d["year"], 320)),
        fig_season=_div(_fig_season(d["season"])),
    )


def write(con: sqlite3.Connection, p: Panel, store_id: str, path: Path | None = None, **kwargs) -> Path:
    path = path or DOCS / "store_report.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(collect(con, p, store_id, **kwargs)), encoding="utf-8")
    return path
