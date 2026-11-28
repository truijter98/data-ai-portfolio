from __future__ import annotations

import tempfile
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd
import yaml

from viz.style import AQUA, BASELINE, BLUE, CONTEXT, DIVERGING, INK, INK_2, ORANGE, SEQ, STATUS, bar_ends, save, subtitle

ROOT = Path(__file__).resolve().parent.parent


def forecast_charts() -> None:
    from forecasting.abc_xyz import classify, matrix
    from forecasting.inventory import simulate_policy
    from forecasting.models import GradientBoostingForecaster, backtest, interval_forecast
    from shared import pharmadistrib

    ds = pharmadistrib.load()
    sku = "PD-1001"
    s = ds.sales[ds.sales.sku == sku].sort_values("week")
    train, test = s.iloc[:-12], s.iloc[-12:]
    fc = interval_forecast(train, 12, test.promo.to_numpy())
    hist = train.iloc[-52:]

    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(hist.week, hist.units, color=CONTEXT, lw=1.6)
    ax.fill_between(fc.week, fc.lower, fc.upper, color=BLUE, alpha=0.15, lw=0)
    ax.plot(fc.week, fc.forecast, color=BLUE, lw=2)
    ax.plot(test.week, test.units, color=INK, lw=0, marker="o", ms=4.5)
    ax.axvline(fc.week.iloc[0], color=BASELINE, lw=1, ls=(0, (3, 3)))
    ax.annotate("History", (hist.week.iloc[0], hist.units.iloc[0]), xytext=(0, -16), textcoords="offset points", color=INK_2, fontsize=9)
    ax.annotate("Forecast with 80% interval", (fc.week.iloc[3], fc.upper.iloc[3]), xytext=(-10, 12), textcoords="offset points", color=BLUE, fontsize=9)
    ax.annotate("Actual", (test.week.iloc[-1], test.units.iloc[-1]), xytext=(6, -4), textcoords="offset points", color=INK, fontsize=9)
    ax.set_title("Cold & flu product: 12-week forecast with uncertainty band")
    subtitle(ax, "Gradient boosting with lag, seasonality and promo features · interval from out-of-sample errors")
    ax.set_ylabel("Units per week")
    ax.set_ylim(bottom=0)
    save(fig, "forecast_interval")

    results = pd.concat([backtest(ds.sales, k, 4) for k in ds.products.sku], ignore_index=True)
    summary = results.groupby("model").apply(lambda g: g.abs_error_units.sum() / g.actual_units.sum(), include_groups=False).sort_values()
    labels = {"gradient_boosting": "Gradient boosting", "seasonal_naive": "Seasonal naive", "moving_average": "8-week moving average"}
    fig, ax = plt.subplots(figsize=(8, 2.8))
    colors = [BLUE if m == "gradient_boosting" else CONTEXT for m in summary.index]
    ax.barh([labels[m] for m in summary.index][::-1], summary.values[::-1], color=colors[::-1], height=0.55)
    for i, v in enumerate(summary.values[::-1]):
        ax.text(v + 0.003, i, f"{v:.1%}", va="center", color=INK, fontsize=10)
    ax.xaxis.set_major_locator(mtick.MultipleLocator(0.05))
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax.grid(axis="y", visible=False)
    ax.set_title("Forecast error (WAPE), lower is better")
    subtitle(ax, "Rolling backtest · 30 SKUs × 6 folds × 4 weeks")
    bar_ends(ax)
    save(fig, "forecast_accuracy")

    c = classify(ds.sales, ds.products)
    counts, value = matrix(c), matrix(c, "value")
    fig, ax = plt.subplots(figsize=(6, 4.4))
    share = value / value.values.sum()
    cmap = plt.matplotlib.colors.LinearSegmentedColormap.from_list("seq", SEQ)
    ax.imshow(share.values, cmap=cmap, vmin=0, vmax=share.values.max())
    for i in range(3):
        for j in range(3):
            v = share.values[i, j]
            ax.text(j, i, f"{counts.values[i, j]} SKUs\n{v:.0%} of value", ha="center", va="center", fontsize=9.5, color="white" if v > share.values.max() * 0.55 else INK)
    ax.set_xticks(range(3), ["X: stable", "Y: variable", "Z: erratic"])
    ax.set_yticks(range(3), ["A: top 80%", "B: next 15%", "C: last 5%"])
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    ax.set_title("ABC/XYZ segmentation of the assortment")
    subtitle(ax, "Rows: share of purchase value · columns: demand variability (CV)")
    save(fig, "abc_xyz")

    lead = ds.suppliers.set_index("supplier_id").lead_time_days
    p = ds.products.set_index("sku").loc[sku]
    tr, te = s.iloc[:-26], s.iloc[-26:]
    err = results[results.sku == sku].groupby("model").apply(lambda g: g.abs_error_units.sum() / len(g) / 4 * 1.25, include_groups=False)
    gb = GradientBoostingForecaster().fit(tr).predict(tr, 26, te.promo.to_numpy())
    ma = np.repeat(tr.units.iloc[-8:].mean(), 26)
    demand = te.units.to_numpy(float)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    stats = {}
    for name, f, e, color in (("Moving-average policy", ma, err["moving_average"], CONTEXT), ("ML forecast policy", gb, err["gradient_boosting"], BLUE)):
        levels = _stock_path(demand, f, e, lead[p.supplier_id], int(p.moq_units))
        stats[name] = (sum(1 for l in levels if l <= 0), float(np.mean(levels)))
        ax.plot(te.week, levels, color=color, lw=2, drawstyle="steps-post")
        ax.annotate(name, (te.week.iloc[-1], levels[-1]), xytext=(6, 0), textcoords="offset points", color=color if color != CONTEXT else INK_2, fontsize=9, va="center")
    ma_out, gb_out = stats["Moving-average policy"][0], stats["ML forecast policy"][0]
    ax.set_title("Flu season: the moving average runs dry, the ML forecast keeps up")
    subtitle(ax, f"26-week replenishment simulation on unseen demand · weeks at zero stock: moving average {ma_out}, ML {gb_out}")
    ax.set_ylabel("Units on hand")
    ax.set_ylim(bottom=0)
    save(fig, "inventory_simulation")


def _stock_path(demand, forecast, error_std, lead_days, moq):
    import math

    from forecasting.inventory import safety_stock

    lt = max(1, round(lead_days / 7))
    ss = safety_stock(error_std, lead_days)
    on_hand = forecast[0] * (lt + 1) + ss
    pipeline = [0.0] * lt
    levels = []
    for w, d in enumerate(demand):
        on_hand += pipeline.pop(0)
        on_hand -= min(on_hand, d)
        levels.append(on_hand)
        target = forecast[w] * (lt + 1) + ss
        pos = on_hand + sum(pipeline)
        pipeline.append(max(moq, math.ceil((target - pos) / moq) * moq) if pos < target else 0.0)
    return levels


def supplier_chart() -> None:
    from procurement_agent.scorecard import scorecard
    from shared import pharmadistrib

    card = scorecard(pharmadistrib.load()).sort_values("otif")
    fig, ax = plt.subplots(figsize=(8, 3.2))
    colors = {"Preferred": STATUS["good"], "Watch": STATUS["warning"], "Improve": STATUS["critical"]}
    ax.barh(card.name, card.otif, color=[colors[r] for r in card.rating], height=0.55)
    for i, (v, r) in enumerate(zip(card.otif, card.rating)):
        mark = {"Preferred": "✓", "Watch": "!", "Improve": "✕"}[r]
        ax.text(v + 0.005, i, f"{v:.0%}  {mark} {r}", va="center", color=INK, fontsize=9.5)
    ax.set_xlim(0.5, 1.1)
    ax.set_xticks([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax.grid(axis="y", visible=False)
    ax.set_title("Supplier scorecard: on time, in full (OTIF)")
    subtitle(ax, "52 weeks of receipts · rating combines OTIF (50%), price index (30%) and quality (20%)")
    bar_ends(ax)
    save(fig, "supplier_scorecard")


def data_quality_chart() -> None:
    from data_quality.checks import run_checks
    from data_quality.sample_data import dirty_products, returns
    from shared import pharmadistrib

    config = yaml.safe_load((ROOT / "data_quality" / "rules.yaml").read_text(encoding="utf-8"))
    products = dirty_products()
    findings = [f for f in run_checks({"products": products, "suppliers": pharmadistrib.SUPPLIERS, "returns": returns(products)}, config) if f.failed_rows]
    order = {"critical": 0, "major": 1, "minor": 2}
    findings.sort(key=lambda f: (order[f.severity], -f.failed_rows), reverse=True)
    sev_color = {"critical": STATUS["critical"], "major": STATUS["serious"], "minor": STATUS["warning"]}
    fig, ax = plt.subplots(figsize=(8.5, 5))
    labels = [f"{f.rule_id} {f.table}.{f.column} ({f.check})" for f in findings]
    ax.barh(labels, [1 - f.pass_rate for f in findings], color=[sev_color[f.severity] for f in findings], height=0.6)
    for i, f in enumerate(findings):
        ax.text(1 - f.pass_rate + 0.002, i, f"{f.failed_rows}/{f.total_rows} · {f.severity}", va="center", fontsize=8.5, color=INK)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax.set_xlim(0, max(1 - f.pass_rate for f in findings) * 1.35)
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", labelsize=8.5)
    ax.set_title("Master data issues by rule")
    subtitle(ax, "Share of records failing each rule · critical issues block the weekly run")
    bar_ends(ax)
    save(fig, "data_quality")


def kpi_chart() -> None:
    from ops_kpi_pipeline import pipeline as kpi
    from ops_kpi_pipeline.sample_exports import make_exports

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for w in range(36, 48):
            make_exports(base / "inbox", 2026, w)
            kpi.run(2026, w, base=base)
        t = pd.read_excel(base / "output" / "Weekly KPIs.xlsx")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.9))
    fig.subplots_adjust(top=0.74, wspace=0.25)
    for ax, col, target, title, fmt in (
        (axes[0], "on_time_rate", kpi.TARGETS["on_time_rate"], "On-time rate", mtick.PercentFormatter(1, decimals=1)),
        (axes[1], "scans_per_hour", kpi.TARGETS["scans_per_hour"], "Inbound scans per hour", mtick.FormatStrFormatter("%.0f")),
    ):
        below = t[col] < target
        ax.plot(t.week, t[col], color=BLUE, lw=2, marker="o", ms=4)
        ax.scatter(t.week[below], t[col][below], s=60, facecolor="white", edgecolor=STATUS["critical"], lw=1.8, zorder=3)
        ax.axhline(target, color=INK_2, lw=1, ls=(0, (4, 3)))
        ax.text(len(t) - 0.6, target, " target", color=INK_2, fontsize=8.5, va="bottom", ha="right")
        ax.set_title(title, fontsize=11.5)
        ax.yaxis.set_major_formatter(fmt)
        ax.tick_params(axis="x", rotation=45, labelsize=8)
        ax.grid(axis="x", visible=False)
    fig.suptitle("Weekly warehouse KPIs, built automatically every Monday", x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK, y=0.99)
    fig.text(0.01, 0.905, "Red rings mark weeks below target · 12 weeks of generated WMS exports", color=INK_2, fontsize=9.5)
    save(fig, "kpi_trend")


def trading_chart() -> None:
    from swing_trading.backtest import Config, run, synthetic_prices

    prices = synthetic_prices()
    base = run(prices, Config())
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, gridspec_kw={"height_ratios": [3, 1.3]})
    for seed in (1, 2, 3):
        eq = run(prices, Config(variant="C", seed=seed))["equity"]
        ax.plot(eq.index, eq / 1000, color=CONTEXT, lw=1.2)
    ax.plot(base["equity"].index, base["equity"] / 1000, color=BLUE, lw=2)
    ax.annotate("Strategy A", (base["equity"].index[-1], base["equity"].iloc[-1] / 1000), xytext=(6, 0), textcoords="offset points", color=BLUE, fontsize=9, va="center")
    ax.annotate("Random filter, 3 seeds", (eq.index[-1], eq.iloc[-1] / 1000), xytext=(6, -10), textcoords="offset points", color=INK_2, fontsize=9, va="center")
    ax.set_ylabel("Equity (EUR k)")
    ax.set_title("The strategy is indistinguishable from its random twin")
    subtitle(ax, "Synthetic random-walk prices, so this is the correct result: no edge exists to be found")
    dd = base["equity"] / base["equity"].cummax() - 1
    ax2.fill_between(dd.index, dd, 0, color=STATUS["critical"], alpha=0.25, lw=0)
    ax2.plot(dd.index, dd, color=STATUS["critical"], lw=1.2)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax2.set_ylabel("Drawdown A")
    save(fig, "trading_equity")


def customer_charts() -> None:
    from customer_analytics.run import analyse

    r = analyse()
    d, eco = r["data"], r["economics"]

    cust = d.customers.assign(churned=d.customers.churned_on.notna())
    otif = d.orders.assign(otif=lambda x: x.on_time & x.in_full, region=lambda x: x.customer_id.map(cust.set_index("customer_id").region)).groupby("region").otif.mean()
    churn = cust.groupby("region").churned.mean().sort_values()
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    hi = churn.idxmax()
    axes[0].barh(churn.index, churn.values, color=[ORANGE if r_ == hi else CONTEXT for r_ in churn.index], height=0.6)
    axes[1].barh(churn.index, otif.reindex(churn.index).values, color=[ORANGE if r_ == hi else CONTEXT for r_ in churn.index], height=0.6)
    for i, (c, o) in enumerate(zip(churn.values, otif.reindex(churn.index).values)):
        axes[0].text(c + 0.01, i, f"{c:.0%}", va="center", fontsize=9.5, color=INK)
        axes[1].text(o + 0.005, i, f"{o:.0%}", va="center", fontsize=9.5, color=INK)
    axes[0].set_title("Customers lost (2 years)", fontsize=11.5)
    axes[1].set_title("Orders on time and in full", fontsize=11.5)
    axes[1].set_xlim(0.6, 1.0)
    for ax in axes:
        ax.xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
        ax.grid(axis="y", visible=False)
        bar_ends(ax)
    fig.suptitle(f"Where service slips, customers leave: {hi}", x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK, y=1.02)
    fig.subplots_adjust(top=0.82)
    save(fig, "customer_churn_region")

    drivers = r["churn_drivers"].head(10)[::-1]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.barh(drivers.index.str.replace("_", " "), drivers.values, color=[DIVERGING["pos"] if v > 0 else DIVERGING["neg"] for v in drivers.values], height=0.6)
    ax.axvline(0, color=BASELINE, lw=1)
    ax.grid(axis="y", visible=False)
    ax.text(0.99, -0.13, "→ more likely to leave", transform=ax.transAxes, ha="right", color=DIVERGING["pos"], fontsize=9)
    ax.text(0.01, -0.13, "← more likely to stay", transform=ax.transAxes, ha="left", color=DIVERGING["neg"], fontsize=9)
    ax.set_title("What predicts that a customer stops ordering")
    ev = r["churn_eval"].loc["logistic_regression"]
    subtitle(ax, f"Logistic regression coefficients on standardised features · ROC AUC {ev.roc_auc:.2f}, top-10% lift {ev.lift_top_10pct:.1f}×")
    bar_ends(ax)
    save(fig, "churn_drivers")

    e = eco.sort_values("net_margin", ascending=False)
    cum = e.net_margin.cumsum() / 1000
    x = np.arange(1, len(e) + 1) / len(e)
    fig, ax = plt.subplots(figsize=(8.5, 4))
    ax.plot(x, cum, color=BLUE, lw=2)
    peak = int(cum.values.argmax())
    ax.scatter([x[peak]], [cum.iloc[peak]], color=BLUE, s=40, zorder=3)
    ax.annotate(f"Peak EUR {cum.iloc[peak]:,.0f}k at {x[peak]:.0%} of customers", (x[peak], cum.iloc[peak]), xytext=(-8, -18), textcoords="offset points", ha="right", fontsize=9, color=INK)
    ax.annotate(f"Final EUR {cum.iloc[-1]:,.0f}k: the last {(1 - x[peak]):.0%} cost money to serve", (1, cum.iloc[-1]), xytext=(-6, -38), textcoords="offset points", ha="right", fontsize=9, color=INK_2)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax.set_ylim(0, cum.max() * 1.08)
    ax.set_xlabel("Customers, ranked from most to least profitable")
    ax.set_ylabel("Cumulative net margin (EUR k)")
    ax.set_title("Cost-to-serve 'whale curve'")
    subtitle(ax, "Net margin after delivery (EUR 18/drop), handling (EUR 0.90/line) and rush orders (EUR 25)")
    save(fig, "whale_curve")

    prof = r["segment_profile"][[c for c in r["segment_profile"].columns if c.startswith("share_")]]
    prof.columns = [c.replace("share_", "") for c in prof.columns]
    cmap = plt.matplotlib.colors.LinearSegmentedColormap.from_list("seq", SEQ)
    fig, ax = plt.subplots(figsize=(8.5, 2.9))
    ax.imshow(prof.values, cmap=cmap, vmin=0, vmax=prof.values.max(), aspect="auto")
    for i in range(prof.shape[0]):
        for j in range(prof.shape[1]):
            v = prof.values[i, j]
            ax.text(j, i, f"{v:.0%}", ha="center", va="center", fontsize=9.5, color="white" if v > prof.values.max() * 0.55 else INK)
    counts = r["segments"].segment_name.value_counts()
    ax.set_yticks(range(len(prof)), [f"{n} ({counts[n]} stores)" for n in prof.index])
    ax.set_xticks(range(prof.shape[1]), prof.columns)
    ax.grid(False)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title("Store segments found by k-means: share of revenue per category")
    subtitle(ax, "Drugstores and pharmacies · features: category mix, order frequency, lines per order, rush share")
    save(fig, "store_segments")

    risk = r["call_list"][::-1]
    fig, ax = plt.subplots(figsize=(8.5, 4))
    ax.barh(risk.name, risk.value_at_risk / 1000, color=ORANGE, height=0.6)
    for i, (v, p_, nm) in enumerate(zip(risk.value_at_risk / 1000, risk.churn_risk, risk.net_margin / 1000)):
        ax.text(v + risk.value_at_risk.max() / 1000 * 0.015, i, f"EUR {v:,.1f}k · {p_:.1%} of EUR {nm:,.0f}k", va="center", fontsize=9, color=INK)
    ax.set_xlim(0, (risk.value_at_risk.max() / 1000) * 1.5)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Expected yearly net margin loss (EUR k)")
    ax.set_title("Call list: where churn would hurt most")
    subtitle(ax, "Probability of stopping within 13 weeks × last-12-month net margin")
    bar_ends(ax)
    save(fig, "value_at_risk")


def store_charts() -> None:
    from store_insights import pipeline, pos_data
    from store_insights.forecast import evaluate, load_panel
    from store_insights.run import replay_summary, totals

    con = pipeline.connect()
    p = load_panel(con)
    scores = evaluate(p).drop(columns="fallback_to_last_year").mean().sort_values(ascending=False)
    labels = {
        "same_week_last_year": "Same week last year (naive rule)",
        "pooled_model": "One pooled ML model for all stores",
        "store_model_with_trend": "Per-store model with a trend term",
        "store_model": "Per-store model, shared seasonal profile",
        "new_store": "New store: only 8 weeks of own data",
    }
    fig, ax = plt.subplots(figsize=(8.5, 3.4))
    ax.barh([labels[k] for k in scores.index], scores.values, color=[BLUE if k == "store_model" else CONTEXT for k in scores.index], height=0.58)
    for i, v in enumerate(scores.values):
        ax.text(v + 0.003, i, f"{v:.1%}", va="center", fontsize=10, color=INK)
    ax.xaxis.set_major_locator(mtick.MultipleLocator(0.05))
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax.set_xlim(0, scores.max() * 1.15)
    ax.grid(axis="y", visible=False)
    ax.set_title("Forecast error per store and category (WAPE), lower is better")
    subtitle(ax, "24 stores · 52 test weeks · forecasts made 1 to 4 weeks ahead")
    bar_ends(ax)
    save(fig, "store_forecast_variants")

    r = replay_summary(pos_data.load(), p)
    t = totals(r)[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.2), sharey=True)
    colors = [BLUE, BLUE, CONTEXT]
    axes[0].barh(t.index, t.lost_sales_pct_of_demand, color=colors, height=0.55)
    axes[1].barh(t.index, t.average_stock_eur / 1000, color=colors, height=0.55)
    for i, (a, b) in enumerate(zip(t.lost_sales_pct_of_demand, t.average_stock_eur / 1000)):
        axes[0].text(a + 0.04, i, f"{a:.2f}%", va="center", fontsize=10, color=INK)
        axes[1].text(b + 6, i, f"EUR {b:,.0f}k", va="center", fontsize=10, color=INK)
    axes[0].set_title("Demand lost to empty shelves", fontsize=11.5)
    axes[1].set_title("Average stock, 24 stores", fontsize=11.5)
    axes[0].set_xlim(0, t.lost_sales_pct_of_demand.max() * 1.3)
    axes[1].set_xlim(0, t.average_stock_eur.max() / 1000 * 1.3)
    axes[0].xaxis.set_major_locator(mtick.MultipleLocator(1))
    axes[0].xaxis.set_major_formatter(mtick.PercentFormatter(100, decimals=0))
    for ax in axes:
        ax.grid(axis="y", visible=False)
        bar_ends(ax)
    axes[1].set_xlabel("EUR k")
    fig.suptitle("Order advice replayed over 26 weeks with the same customer demand", x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK, y=1.02)
    fig.subplots_adjust(top=0.8, wspace=0.08)
    save(fig, "store_advice_replay")

    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.scatter(r.lines_ordered_pct, r.lost_pct_own, s=64, color=CONTEXT, edgecolor="white", linewidth=1.5, label="Own ordering", zorder=3)
    ax.scatter(r.lines_ordered_pct, r.lost_pct_weekly, s=64, color=BLUE, edgecolor="white", linewidth=1.5, label="Advice, complete list every week", zorder=3)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(100, decimals=0))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(100, decimals=0))
    ax.set_xlabel("Share of order lines the store actually placed each week")
    ax.set_ylabel("Demand lost to empty shelves")
    ax.set_ylim(-0.4, r.lost_pct_own.max() * 1.1)
    ax.legend(loc="upper right")
    ax.set_title("Forgotten order lines, not bad forecasts, empty the shelves")
    subtitle(ax, "One dot per store · last 26 weeks · correlation between lines placed and lost demand: " + f"{np.corrcoef(r.lines_ordered_pct, r.lost_pct_own)[0, 1]:.2f}")
    save(fig, "store_lines_vs_lost")


def metrics_charts() -> None:
    import duckdb

    from metrics_layer.generate import DB

    con = duckdb.connect(str(DB), read_only=True)
    m = con.execute(
        "select month, sum(arr) as arr, sum(new_arr) as new, sum(expansion_arr) as expansion, sum(contraction_arr + churned_arr) as lost "
        "from marts.fct_arr_monthly group by 1 order by 1"
    ).df()
    con.close()
    m["month"] = pd.to_datetime(m.month)
    last = m.tail(12)
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(9, 6), gridspec_kw={"height_ratios": [1.3, 1]}, sharex=False)
    ax.plot(m.month, m.arr / 1e6, color=BLUE, lw=2)
    ax.annotate(f"EUR {m.arr.iloc[-1] / 1e6:.2f}M", (m.month.iloc[-1], m.arr.iloc[-1] / 1e6), xytext=(6, 0), textcoords="offset points", va="center", color=INK, fontsize=10)
    ax.set_ylabel("ARR (EUR M)")
    ax.set_ylim(bottom=0)
    ax.set_title("ARR and the monthly bridge behind it")
    subtitle(ax, "Fictional SaaS company · ARR at fixed plan FX rates · the bridge reconciles to the cent in every month (dbt test)")
    width = 20
    ax2.bar(last.month, last.new / 1000, width=width, color=BLUE, label="New")
    ax2.bar(last.month, last.expansion / 1000, width=width, bottom=last.new / 1000, color=AQUA, label="Expansion")
    ax2.bar(last.month, -last.lost / 1000, width=width, color=ORANGE, label="Contraction and churn")
    ax2.axhline(0, color=BASELINE, lw=1)
    ax2.set_ylabel("Change in ARR (EUR k)")
    ax2.legend(loc="upper left", ncol=3)
    ax2.grid(axis="x", visible=False)
    ax2.set_ylim(top=(last.new + last.expansion).max() / 1000 * 1.3)
    bar_ends(ax2)
    fig.subplots_adjust(hspace=0.3)
    save(fig, "metrics_arr_bridge")


def main() -> None:
    for fn in (forecast_charts, supplier_chart, data_quality_chart, kpi_chart, trading_chart, customer_charts, store_charts, metrics_charts):
        fn()
        print("done", fn.__name__)


if __name__ == "__main__":
    main()
