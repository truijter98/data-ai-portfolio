from __future__ import annotations

import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

SETUP = """import sys, warnings
from pathlib import Path
sys.path.insert(0, str(Path.cwd().parent))
warnings.filterwarnings("ignore")
import pandas as pd, numpy as np
import matplotlib.pyplot as plt
import viz.style as st
pd.set_option("display.width", 140, "display.max_columns", 20)
%matplotlib inline"""

CUSTOMERS = [
    new_markdown_cell(
        "# Machine learning per drugstore: segments, churn and assortment\n\n"
        "**Question:** which stores are alike, which are about to leave, and what should each store be selling that it isn't?\n\n"
        "Data: 180 fictional customers of PharmaDistrib (drugstores, pharmacies, hospitals) with two years of orders. "
        "The generator hides one real-world mechanism on purpose: customers who get poor deliveries are more likely to leave. "
        "The analysis has to find it."
    ),
    new_code_cell(SETUP),
    new_markdown_cell("## 1. The data"),
    new_code_cell(
        "from shared.customers import load\n"
        "d = load()\n"
        "print(f\"{len(d.customers)} customers · {len(d.orders):,} orders · {len(d.lines):,} order lines\")\n"
        "d.customers.groupby('type').agg(customers=('customer_id', 'size'), churned=('churned_on', lambda s: s.notna().mean())).style.format({'churned': '{:.0%}'})"
    ),
    new_code_cell(
        "weekly = d.orders.set_index('date').resample('W').value_eur.sum() / 1000\n"
        "fig, ax = plt.subplots(figsize=(9, 3))\n"
        "ax.plot(weekly.index, weekly.values, color=st.BLUE)\n"
        "ax.set_title('Weekly revenue, all customers (EUR k)')\n"
        "st.subtitle(ax, 'The slow decline is churn, not seasonality')\n"
        "plt.show()"
    ),
    new_markdown_cell(
        "## 2. Features per store\n\n"
        "For every customer at a given date: order frequency and its trend, revenue, lines per order, delivery performance (OTIF), "
        "rush orders, days since the last order, and the revenue mix across six product categories."
    ),
    new_code_cell(
        "from customer_analytics.features import snapshot_features\n"
        "now = d.orders.date.max() + pd.Timedelta(days=1)\n"
        "f = snapshot_features(d, now)\n"
        "f[f.orders_26w > 0].filter(regex='orders_26w|order_trend|otif_8w|share_').head().round(2)"
    ),
    new_markdown_cell(
        "## 3. Store segments with k-means\n\n"
        "Only drugstores and pharmacies that ordered in the last 26 weeks. Features are standardised; k is chosen by silhouette score rather than by eye."
    ),
    new_code_cell(
        "from customer_analytics.models import segment_stores\n"
        "stores = f[(f.type != 'hospital') & (f.orders_26w > 0)]\n"
        "segments, profile, info = segment_stores(stores)\n"
        "print('silhouette by k:', info['silhouette'], '-> k =', info['k'])\n"
        "segments.groupby('segment_name').agg(stores=('type', 'size'), orders_26w=('orders_26w', 'median'), lines_per_order=('lines_per_order', 'median')).round(1)"
    ),
    new_code_cell(
        "prof = profile.filter(like='share_').rename(columns=lambda c: c.replace('share_', ''))\n"
        "fig, ax = plt.subplots(figsize=(9, 2.8))\n"
        "cmap = plt.matplotlib.colors.LinearSegmentedColormap.from_list('seq', st.SEQ)\n"
        "ax.imshow(prof.values, cmap=cmap, aspect='auto')\n"
        "for i in range(prof.shape[0]):\n"
        "    for j in range(prof.shape[1]):\n"
        "        v = prof.values[i, j]\n"
        "        ax.text(j, i, f'{v:.0%}', ha='center', va='center', color='white' if v > prof.values.max() * 0.55 else st.INK)\n"
        "ax.set_xticks(range(prof.shape[1]), prof.columns); ax.set_yticks(range(len(prof)), prof.index)\n"
        "ax.grid(False); ax.set_title('Revenue mix per segment')\n"
        "plt.show()"
    ),
    new_markdown_cell(
        "Three clear store types emerge: a **health & OTC** group (pain relief, cold & flu, gastro), a **seasonal & wellness** group led by vitamins, "
        "and a **beauty & derma** group. Each needs a different assortment, promotion calendar and account manager pitch."
    ),
    new_markdown_cell(
        "## 4. Predicting churn\n\n"
        "Training set: 20 snapshots over two years. Label: the customer stops ordering within the next 13 weeks. "
        "Cross-validation is **grouped by customer**, so the model is never tested on a store it has already seen."
    ),
    new_code_cell(
        "from customer_analytics import models as m\n"
        "train = m.churn_training_set(d)\n"
        "print(f'{len(train):,} customer-snapshots, {train.label.mean():.1%} positive')\n"
        "m.evaluate_churn(train)"
    ),
    new_markdown_cell(
        "Both models beat the naive rule 'longest time since last order' (AUC 0.59). The logistic regression is chosen: "
        "it ranks better than gradient boosting, its predicted churn rate is close to the actual rate (so the scores can be read as probabilities), "
        "and its coefficients can be explained to a sales manager. With only 2.8% positives, the simpler model generalises better."
    ),
    new_code_cell(
        "model, drivers = m.fit_churn(train)\n"
        "top = drivers.head(10)[::-1]\n"
        "fig, ax = plt.subplots(figsize=(8, 4))\n"
        "ax.barh(top.index.str.replace('_', ' '), top.values, color=[st.DIVERGING['pos'] if v > 0 else st.DIVERGING['neg'] for v in top.values])\n"
        "ax.axvline(0, color=st.BASELINE); ax.grid(axis='y', visible=False)\n"
        "ax.set_title('Churn drivers (standardised coefficients)')\n"
        "st.subtitle(ax, 'Right = more likely to leave')\n"
        "plt.show()"
    ),
    new_code_cell(
        "region = d.customers.assign(churned=d.customers.churned_on.notna()).groupby('region').churned.mean()\n"
        "otif = d.orders.assign(otif=lambda x: x.on_time & x.in_full).groupby(d.orders.customer_id.map(d.customers.set_index('customer_id').region)).otif.mean()\n"
        "pd.DataFrame({'churn rate': region, 'OTIF': otif}).sort_values('churn rate', ascending=False).style.format('{:.0%}')"
    ),
    new_markdown_cell(
        "The model found the hidden mechanism: **West Flanders** has by far the worst delivery performance and loses most customers, "
        "while falling order frequency and recent delivery failures raise the risk everywhere. The fix is not a discount but the delivery route."
    ),
    new_markdown_cell("## 5. This week's call list\n\nRisk alone is not enough: a small store at 15% matters less than a hospital at 5%. The list ranks by expected loss: probability of stopping within 13 weeks × last-12-month net margin."),
    new_code_cell(
        "from customer_analytics.features import customer_economics\n"
        "eco = customer_economics(d)\n"
        "risk = m.score_current(d, model).join(eco[['name', 'net_margin']])\n"
        "risk['value_at_risk'] = (risk.net_margin.clip(lower=0) * risk.churn_risk).round(0)\n"
        "risk.sort_values('value_at_risk', ascending=False)[['name', 'region', 'churn_risk', 'otif_8w', 'order_trend', 'net_margin', 'value_at_risk']].head(10).round(2)"
    ),
    new_markdown_cell(
        "## 6. What should each store be selling?\n\n"
        "For every store: products that at least half of its segment peers buy, but this store doesn't, with the expected weekly revenue scaled to the store's size. The totals are an upper bound: they assume every store sells the product as well as its peers do."
    ),
    new_code_cell(
        "from customer_analytics.models import assortment_gaps\n"
        "gaps = assortment_gaps(d, segments)\n"
        "store = gaps.customer_id.iloc[0]\n"
        "print(d.customers.set_index('customer_id').loc[store, 'name'], '·', segments.loc[store, 'segment_name'])\n"
        "gaps[gaps.customer_id == store].head(5)"
    ),
    new_code_cell(
        "top3 = gaps.groupby('customer_id').head(3)\n"
        "per_segment = top3.groupby('customer_id').expected_weekly_revenue.sum().groupby(segments.segment_name).sum() * 52 / 1000\n"
        "per_segment.round(0).rename('upper bound, top 3 gaps per store (EUR k / year)').to_frame()"
    ),
    new_markdown_cell(
        "## 7. Conclusions\n\n"
        "1. **Three store segments** with distinct assortments: use them for promotions, account plans and category reviews.\n"
        "2. **Churn is a service problem first.** The strongest driver is a region with poor OTIF. Fixing delivery there protects more margin than any discount.\n"
        "3. **A weekly call list** ranks at-risk customers by margin at stake, so account managers spend time where it matters.\n"
        "4. **Assortment gaps** per store give account managers a concrete, data-backed conversation.\n\n"
        "*Synthetic data; the method is what transfers.*"
    ),
]

FORECAST = [
    new_markdown_cell(
        "# Forecasting walkthrough: from baseline to stock decision\n\n"
        "How much should a pharmaceutical wholesaler hold of each product? This notebook goes from raw weekly sales to a reorder point, "
        "and checks every step against a simpler alternative."
    ),
    new_code_cell(SETUP),
    new_code_cell(
        "from shared import pharmadistrib\n"
        "ds = pharmadistrib.load()\n"
        "by_cat = ds.sales.merge(ds.products[['sku', 'category']]).groupby(['week', 'category']).units.sum().unstack()\n"
        "fig, ax = plt.subplots(figsize=(9, 3.5))\n"
        "for cat, color in zip(['Cold & Flu', 'Allergy', 'Pain Relief'], st.SERIES):\n"
        "    ax.plot(by_cat.index, by_cat[cat] / 1000, color=color, label=cat)\n"
        "ax.legend(loc='upper left', ncol=3); ax.set_title('Weekly units by category (k)')\n"
        "st.subtitle(ax, 'Opposite seasons: flu peaks in winter, allergy in spring')\n"
        "plt.show()"
    ),
    new_markdown_cell("## ABC/XYZ: not every product deserves the same attention"),
    new_code_cell(
        "from forecasting.abc_xyz import classify, matrix\n"
        "c = classify(ds.sales, ds.products)\n"
        "matrix(c)"
    ),
    new_code_cell("c.groupby('segment').agg(skus=('sku', 'size'), service_level=('service_level', 'first'), policy=('policy', 'first'))"),
    new_markdown_cell("## Backtest: does machine learning beat simple rules?"),
    new_code_cell(
        "from forecasting.models import backtest\n"
        "res = pd.concat([backtest(ds.sales, s, 4) for s in ds.products.sku], ignore_index=True)\n"
        "summary = res.groupby('model').apply(lambda g: pd.Series({'WAPE': g.abs_error_units.sum() / g.actual_units.sum(), 'bias': g.bias.mean()}), include_groups=False)\n"
        "summary.sort_values('WAPE').style.format('{:.1%}')"
    ),
    new_code_cell(
        "per_sku = res.pivot_table(index='sku', columns='model', values='abs_error_units', aggfunc='sum')\n"
        "wins = (per_sku.gradient_boosting < per_sku[['seasonal_naive', 'moving_average']].min(axis=1)).mean()\n"
        "print(f'Gradient boosting is the most accurate model for {wins:.0%} of SKUs')"
    ),
    new_markdown_cell("## Uncertainty: an interval, not just a number"),
    new_code_cell(
        "from forecasting.models import interval_forecast\n"
        "s = ds.sales[ds.sales.sku == 'PD-1001'].sort_values('week')\n"
        "tr, te = s.iloc[:-12], s.iloc[-12:]\n"
        "fc = interval_forecast(tr, 12, te.promo.to_numpy())\n"
        "fig, ax = plt.subplots(figsize=(9, 3.5))\n"
        "ax.plot(tr.week.iloc[-40:], tr.units.iloc[-40:], color=st.CONTEXT)\n"
        "ax.fill_between(fc.week, fc.lower, fc.upper, color=st.BLUE, alpha=0.15, lw=0)\n"
        "ax.plot(fc.week, fc.forecast, color=st.BLUE)\n"
        "ax.plot(te.week, te.units, 'o', color=st.INK, ms=4)\n"
        "ax.set_title('12-week forecast with 80% interval'); ax.set_ylim(bottom=0)\n"
        "plt.show()\n"
        "print(f\"{((te.units.to_numpy() >= fc.lower) & (te.units.to_numpy() <= fc.upper)).mean():.0%} of actual weeks fall inside the interval\")"
    ),
    new_markdown_cell("## From forecast to decision"),
    new_code_cell(
        "from forecasting.inventory import min_max\n"
        "p = ds.products.set_index('sku').loc['PD-1001']\n"
        "inv = ds.inventory.set_index('sku').loc['PD-1001']\n"
        "lead = ds.suppliers.set_index('supplier_id').lead_time_days[p.supplier_id]\n"
        "err = (fc.upper - fc.lower).mean() / 2.56\n"
        "mm = min_max('PD-1001', fc.forecast.iloc[:4].mean(), err, lead, 1, inv.on_hand + inv.on_order, int(p.moq_units))\n"
        "pd.Series({'weekly forecast': mm.weekly_demand, 'safety stock': mm.safety_stock, 'reorder point (min)': mm.reorder_point, 'max level': mm.max_level, 'position': inv.on_hand + inv.on_order, 'order now': mm.order_qty}).round(0)"
    ),
]


def build(name: str, cells: list) -> Path:
    nb = new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}})
    NotebookClient(nb, timeout=900, kernel_name="python3", resources={"metadata": {"path": str(HERE)}}).execute()
    path = HERE / name
    nbformat.write(nb, path)
    return path


if __name__ == "__main__":
    targets = sys.argv[1:] or ["customers", "forecasting"]
    if "customers" in targets:
        print(build("01_customer_segments_and_churn.ipynb", CUSTOMERS))
    if "forecasting" in targets:
        print(build("02_forecasting_walkthrough.ipynb", FORECAST))
