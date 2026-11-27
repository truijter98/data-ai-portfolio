from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from viz.style import BASELINE, BLUE, CONTEXT, GRID, INK, INK_2, ORANGE, SEQ, STATUS

DOCS = Path(__file__).resolve().parent.parent / "docs"
FONT = dict(family="Inter, -apple-system, Segoe UI, sans-serif", color=INK, size=13)


def _layout(fig: go.Figure, height: int = 360) -> go.Figure:
    fig.update_layout(
        font=FONT,
        height=height,
        margin=dict(l=10, r=20, t=30, b=40),
        paper_bgcolor="white",
        plot_bgcolor="white",
        hoverlabel=dict(bgcolor="white", bordercolor=BASELINE, font=dict(color=INK)),
        legend=dict(orientation="h", y=1.02, x=1, xanchor="right", yanchor="bottom"),
    )
    fig.update_xaxes(showgrid=False, linecolor=BASELINE, tickfont=dict(color=INK_2))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=BASELINE, tickfont=dict(color=INK_2))
    return fig


def forecast_explorer() -> go.Figure:
    from forecasting.models import interval_forecast
    from shared import pharmadistrib

    ds = pharmadistrib.load()
    fig = go.Figure()
    skus = ds.products.sku.tolist()
    names = ds.products.set_index("sku").category
    for i, sku in enumerate(skus):
        s = ds.sales[ds.sales.sku == sku].sort_values("week")
        tr, te = s.iloc[:-12], s.iloc[-12:]
        fc = interval_forecast(tr, 12, te.promo.to_numpy())
        hist = tr.iloc[-52:]
        vis = i == 0
        fig.add_trace(go.Scatter(x=hist.week, y=hist.units, name="History", line=dict(color=CONTEXT, width=2), visible=vis, hovertemplate="%{x|%d %b %Y}<br>%{y:,.0f} units<extra>History</extra>"))
        fig.add_trace(go.Scatter(x=list(fc.week) + list(fc.week[::-1]), y=list(fc.upper) + list(fc.lower[::-1]), fill="toself", fillcolor="rgba(37,125,224,0.15)", line=dict(width=0), name="80% interval", visible=vis, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=fc.week, y=fc.forecast, name="Forecast", line=dict(color=BLUE, width=2), visible=vis, hovertemplate="%{x|%d %b %Y}<br>%{y:,.0f} units<extra>Forecast</extra>"))
        fig.add_trace(go.Scatter(x=te.week, y=te.units, name="Actual", mode="markers", marker=dict(color=INK, size=8), visible=vis, hovertemplate="%{x|%d %b %Y}<br>%{y:,.0f} units<extra>Actual</extra>"))
    buttons = []
    for i, sku in enumerate(skus):
        visible = [False] * (4 * len(skus))
        visible[4 * i : 4 * i + 4] = [True] * 4
        buttons.append(dict(label=f"{sku} · {names[sku]}", method="update", args=[{"visible": visible}]))
    _layout(fig, 440)
    fig.update_layout(updatemenus=[dict(buttons=buttons, x=0, xanchor="left", y=1.06, yanchor="bottom", bgcolor="white", bordercolor=BASELINE)], margin=dict(t=70))
    fig.update_yaxes(title="Units per week", rangemode="tozero")
    return fig


def customers_section():
    from customer_analytics.run import analyse

    r = analyse()
    risk = r["risk"].reset_index()
    eco = r["economics"]

    fig1 = go.Figure()
    for label, mask, color in (("Other regions", risk.region != "West Flanders", CONTEXT), ("West Flanders", risk.region == "West Flanders", ORANGE)):
        sub = risk[mask]
        fig1.add_trace(
            go.Scatter(
                x=sub.churn_risk,
                y=sub.net_margin.clip(lower=0) / 1000,
                mode="markers",
                name=label,
                marker=dict(size=10, color=color, line=dict(color="white", width=2)),
                customdata=sub[["name", "otif_8w", "order_trend", "value_at_risk", "region"]].round(2),
                hovertemplate="<b>%{customdata[0]}</b> · %{customdata[4]}<br>Churn probability %{x:.1%}<br>Net margin EUR %{y:,.1f}k / year<br>Expected loss EUR %{customdata[3]:,.0f}<br>OTIF last 8 weeks %{customdata[1]:.0%} · order trend %{customdata[2]}×<extra></extra>",
            )
        )
    _layout(fig1, 420)
    fig1.update_xaxes(title="Probability of stopping within 13 weeks", tickformat=".0%", showgrid=True, gridcolor=GRID, rangemode="tozero")
    fig1.update_yaxes(title="Net margin, last 12 months (EUR k, log scale)", type="log", dtick=1)

    prof = r["segment_profile"][[c for c in r["segment_profile"].columns if c.startswith("share_")]]
    prof.columns = [c.replace("share_", "") for c in prof.columns]
    fig2 = go.Figure(
        go.Heatmap(
            z=prof.values,
            x=[c.replace("Dermatology", "Derma").replace("Pain Relief", "Pain") for c in prof.columns],
            y=prof.index,
            colorscale=[[i / (len(SEQ) - 1), c] for i, c in enumerate(SEQ)],
            text=[[f"{v:.0%}" for v in row] for row in prof.values],
            texttemplate="%{text}",
            hovertemplate="%{y}<br>%{x}: %{z:.0%} of revenue<extra></extra>",
            showscale=False,
            xgap=2,
            ygap=2,
        )
    )
    _layout(fig2, 260)
    fig2.update_xaxes(tickangle=0, side="bottom")

    e = eco.sort_values("net_margin", ascending=False).reset_index()
    e["cum"] = e.net_margin.cumsum() / 1000
    e["pct"] = (e.index + 1) / len(e)
    fig3 = go.Figure(
        go.Scatter(
            x=e.pct,
            y=e.cum,
            line=dict(color=BLUE, width=2),
            customdata=e[["name", "net_margin", "orders", "net_margin_pct"]],
            hovertemplate="<b>%{customdata[0]}</b><br>Net margin EUR %{customdata[1]:,.0f} (%{customdata[3]:.1%})<br>%{customdata[2]} orders<br>Cumulative EUR %{y:,.0f}k<extra></extra>",
        )
    )
    _layout(fig3, 260)
    fig3.update_xaxes(tickformat=".0%", title="Share of customers")
    fig3.update_yaxes(title="Cumulative net margin (EUR k)", rangemode="tozero")
    return fig1, fig2, fig3, r["churn_eval"].loc["logistic_regression"]


def operations_section() -> tuple[go.Figure, go.Figure]:
    from ops_kpi_pipeline import pipeline as kpi
    from ops_kpi_pipeline.sample_exports import make_exports
    from procurement_agent.scorecard import scorecard
    from shared import pharmadistrib

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for w in range(36, 48):
            make_exports(base / "inbox", 2026, w)
            kpi.run(2026, w, base=base)
        t = pd.read_excel(base / "output" / "Weekly KPIs.xlsx")
    fig = make_subplots(rows=1, cols=2, subplot_titles=("On-time rate", "Inbound scans per hour"), horizontal_spacing=0.12)
    for col, (metric, fmt) in enumerate((("on_time_rate", ".1%"), ("scans_per_hour", ".1f")), start=1):
        target = kpi.TARGETS[metric]
        fig.add_trace(go.Scatter(x=t.week, y=t[metric], mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=7, color=[STATUS["critical"] if v < target else BLUE for v in t[metric]]), showlegend=False, hovertemplate=f"%{{x}}<br>%{{y:{fmt}}}<extra></extra>"), row=1, col=col)
        fig.add_hline(y=target, line=dict(color=INK_2, width=1, dash="dash"), annotation_text="target", annotation_font_color=INK_2, row=1, col=col)
    fig.update_yaxes(tickformat=".1%", row=1, col=1)
    _layout(fig, 320)

    card = scorecard(pharmadistrib.load()).sort_values("otif")
    colors = {"Preferred": STATUS["good"], "Watch": STATUS["warning"], "Improve": STATUS["critical"]}
    fig2 = go.Figure(
        go.Bar(
            x=card.otif,
            y=card.name,
            orientation="h",
            marker=dict(color=[colors[r] for r in card.rating]),
            text=[f"{v:.0%} · {r}" for v, r in zip(card.otif, card.rating)],
            textposition="outside",
            customdata=card[["price_index", "avg_delay_days", "quality_issues", "score"]],
            hovertemplate="<b>%{y}</b><br>OTIF %{x:.1%}<br>Price index %{customdata[0]:.3f}<br>Avg delay %{customdata[1]:.2f} days<br>Quality issues %{customdata[2]}<br>Score %{customdata[3]:.3f}<extra></extra>",
        )
    )
    _layout(fig2, 320)
    fig2.update_traces(cliponaxis=False)
    fig2.update_xaxes(tickformat=".0%", range=[0.5, 1.3], tickvals=[0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
    return fig, fig2


def trading_section() -> go.Figure:
    from swing_trading.backtest import Config, run, synthetic_prices

    prices = synthetic_prices()
    fig = go.Figure()
    for seed in (1, 2, 3):
        eq = run(prices, Config(variant="C", seed=seed))["equity"]
        fig.add_trace(go.Scatter(x=eq.index, y=eq / 1000, line=dict(color=CONTEXT, width=1.2), name=f"Random filter (seed {seed})", hovertemplate="%{x|%d %b %Y}<br>EUR %{y:,.1f}k<extra>Random</extra>"))
    a = run(prices, Config())["equity"]
    fig.add_trace(go.Scatter(x=a.index, y=a / 1000, line=dict(color=BLUE, width=2), name="Strategy A", hovertemplate="%{x|%d %b %Y}<br>EUR %{y:,.1f}k<extra>Strategy A</extra>"))
    _layout(fig, 380)
    fig.update_yaxes(title="Equity (EUR k)")
    return fig


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data & AI portfolio — interactive dashboard</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  body {{ margin: 0; background: #f9f9f9; color: #191919; font-family: Inter, -apple-system, "Segoe UI", sans-serif; }}
  header {{ padding: 40px 24px 8px; max-width: 1100px; margin: 0 auto; }}
  h1 {{ font-size: 28px; margin: 0 0 6px; }}
  header p {{ color: #666; margin: 0; max-width: 760px; line-height: 1.5; }}
  nav {{ max-width: 1100px; margin: 16px auto 0; padding: 0 24px; display: flex; gap: 8px; flex-wrap: wrap; }}
  nav a {{ font-size: 14px; color: #191919; text-decoration: none; border: 1px solid #e0e0e0; background: white; padding: 6px 12px; border-radius: 999px; }}
  nav a:hover {{ border-color: #257de0; color: #257de0; }}
  section {{ max-width: 1100px; margin: 0 auto; padding: 24px; }}
  h2 {{ font-size: 20px; margin: 8px 0 12px; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .card {{ background: white; border: 1px solid rgba(11,11,11,0.10); border-radius: 12px; padding: 12px; min-width: 0; }}
  .wide {{ grid-column: 1 / -1; }}
  h3 {{ font-size: 15px; margin: 4px 4px 2px; }}
  .sub {{ color: #666; font-size: 12.5px; margin: 0 4px 4px; line-height: 1.4; }}
  .note {{ color: #666; font-size: 14px; line-height: 1.5; margin: 0 0 12px; }}
  footer {{ max-width: 1100px; margin: 0 auto; padding: 24px; color: #666; font-size: 13px; }}
  @media (max-width: 800px) {{ .grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<header>
  <h1>Data & AI portfolio</h1>
  <p>Interactive views from the projects in <a href="https://github.com/truijter98/data-ai-portfolio">truijter98/data-ai-portfolio</a>. All data is synthetic, generated for a fictional pharmaceutical wholesaler. Hover over any chart for details.</p>
</header>
<nav><a href="store_report.html">Example store report →</a><a href="#customers">Customers</a><a href="#forecasting">Forecasting</a><a href="#operations">Operations & suppliers</a><a href="#trading">Trading research</a></nav>
<section id="customers">
  <h2>Customers: churn, segments and cost-to-serve</h2>
  <p class="note">A churn model (logistic regression, ROC AUC {auc}, {lift}× lift in the top 10%) gives every active drugstore, pharmacy and hospital a probability of stopping within 13 weeks. Set against net margin it shows where a loss would hurt most. K-means groups stores by what they buy, and the whale curve shows which customers cost more to serve than they earn.</p>
  <div class="grid">
    <div class="card wide"><h3>Which customers to call</h3><p class="sub">Every active customer · up and to the right = high risk and high value · orange = West Flanders, where delivery performance is weakest</p>{c1}</div>
    <div class="card"><h3>Store segments (k-means)</h3><p class="sub">Share of revenue per category for each segment of drugstores and pharmacies</p>{c2}</div>
    <div class="card"><h3>Cost-to-serve whale curve</h3><p class="sub">Customers ranked by net margin after delivery, handling and rush-order costs</p>{c3}</div>
  </div>
</section>
<section id="forecasting">
  <h2>Demand forecasting</h2>
  <div class="grid"><div class="card wide"><h3>Forecast explorer</h3><p class="sub">Choose a SKU · 12-week forecast with 80% interval against actual demand</p>{f1}</div></div>
</section>
<section id="operations">
  <h2>Operations & suppliers</h2>
  <div class="grid">
    <div class="card"><h3>Weekly warehouse KPIs</h3><p class="sub">Built automatically from WMS exports · red markers are below target</p>{o1}</div>
    <div class="card"><h3>Supplier scorecard</h3><p class="sub">On time and in full over 52 weeks · the rating also weighs price and quality</p>{o2}</div>
  </div>
</section>
<section id="trading">
  <h2>Trading research</h2>
  <div class="grid"><div class="card wide"><h3>Strategy versus its random twin</h3><p class="sub">Synthetic random-walk prices: a correct backtest finds no edge here</p>{t1}</div></div>
</section>
<footer>Built with Python, scikit-learn and Plotly · regenerate with <code>python -m viz.dashboard</code></footer>
</body>
</html>
"""


def _div(fig: go.Figure) -> str:
    return fig.to_html(full_html=False, include_plotlyjs=False, config={"displaylogo": False, "responsive": True})


def main() -> Path:
    c1, c2, c3, ev = customers_section()
    o1, o2 = operations_section()
    html = PAGE.format(auc=f"{ev.roc_auc:.2f}", lift=f"{ev.lift_top_10pct:.1f}", c1=_div(c1), c2=_div(c2), c3=_div(c3), f1=_div(forecast_explorer()), o1=_div(o1), o2=_div(o2), t1=_div(trading_section()))
    DOCS.mkdir(exist_ok=True)
    out = DOCS / "index.html"
    out.write_text(html, encoding="utf-8")
    (DOCS / ".nojekyll").write_text("")
    print(out, f"{out.stat().st_size / 1e6:.1f} MB")
    return out


if __name__ == "__main__":
    main()
