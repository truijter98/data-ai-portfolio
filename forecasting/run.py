from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from shared import pharmadistrib
from forecasting.inbound import inbound_workload, open_orders_from
from forecasting.inventory import min_max, simulate_policy, stock_value_at_service
from forecasting.models import GradientBoostingForecaster, backtest

OUT = Path(__file__).parent / "output"
HORIZON = 4
MAE_TO_STD = 1.25


def main() -> pd.DataFrame:
    ds = pharmadistrib.load()
    OUT.mkdir(exist_ok=True)
    products = ds.products.set_index("sku")
    lead = ds.suppliers.set_index("supplier_id").lead_time_days

    results = pd.concat([backtest(ds.sales, sku, HORIZON) for sku in products.index], ignore_index=True)
    summary = (
        results.groupby("model")
        .agg(abs_error=("abs_error_units", "sum"), actual=("actual_units", "sum"), bias=("bias", "mean"))
        .assign(wape=lambda d: d.abs_error / d.actual)
        .sort_values("wape")
    )

    err = results.groupby(["sku", "model"]).apply(lambda g: g.abs_error_units.sum() / len(g) / HORIZON * MAE_TO_STD, include_groups=False).unstack()
    value = pd.DataFrame(
        {
            m: [stock_value_at_service(err.loc[s, m], lead[products.loc[s, "supplier_id"]], products.loc[s, "unit_cost_eur"]) for s in err.index]
            for m in err.columns
        },
        index=err.index,
    )
    saving = value["moving_average"].sum() - value["gradient_boosting"].sum()

    sim_rows = []
    for sku in products.index[:10]:
        s = ds.sales[ds.sales.sku == sku].sort_values("week")
        train, test = s.iloc[:-26], s.iloc[-26:]
        lt = lead[products.loc[sku, "supplier_id"]]
        moq = int(products.loc[sku, "moq_units"])
        gb = GradientBoostingForecaster().fit(train).predict(train, 26, test.promo.to_numpy())
        ma = np.repeat(train.units.iloc[-8:].mean(), 26)
        for name, fc, e in (("moving_average", ma, err.loc[sku, "moving_average"]), ("gradient_boosting", gb, err.loc[sku, "gradient_boosting"])):
            sim_rows.append({"sku": sku, "policy": name, **simulate_policy(test.units.to_numpy(float), fc, e, lt, moq)})
    sim = pd.DataFrame(sim_rows).groupby("policy")[["avg_stock_units", "fill_rate", "stockout_weeks"]].mean()

    plan = []
    for sku in products.index:
        s = ds.sales[ds.sales.sku == sku].sort_values("week")
        f = GradientBoostingForecaster().fit(s).predict(s, HORIZON).mean()
        inv = ds.inventory.set_index("sku").loc[sku]
        mm = min_max(sku, f, err.loc[sku, "gradient_boosting"], lead[products.loc[sku, "supplier_id"]], 1, inv.on_hand + inv.on_order, int(products.loc[sku, "moq_units"]))
        plan.append({"sku": sku, "forecast_week": round(mm.weekly_demand), "min_reorder_point": round(mm.reorder_point), "max_level": round(mm.max_level), "position": int(inv.on_hand + inv.on_order), "order_qty": mm.order_qty})
    plan = pd.DataFrame(plan)
    plan.to_csv(OUT / "replenishment_plan.csv", index=False)

    start = (ds.sales.week.max() + pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    inbound = inbound_workload(open_orders_from(ds, start), ds.products, start)
    inbound.to_csv(OUT / "inbound_workload.csv", index=False)

    report = [
        "# Forecast & replenishment report — PharmaDistrib (synthetic data)",
        "",
        "## Forecast accuracy (rolling backtest, 6 folds x 4 weeks, 30 SKUs)",
        summary[["wape", "bias"]].round(3).to_markdown(),
        "",
        f"## Safety stock value at 97% service\n\nGradient boosting vs. moving average: **EUR {saving:,.0f} less safety stock** for the same service level.",
        "",
        "## 26-week replenishment simulation (10 SKUs, average)",
        sim.round(3).to_markdown(),
        "",
        f"## Replenishment advice this week\n\n{int((plan.order_qty > 0).sum())} of {len(plan)} SKUs are at or below their reorder point. See `replenishment_plan.csv`.",
        "",
        "## Inbound workload, next 10 working days",
        inbound.assign(date=inbound.date.dt.strftime("%a %d-%m")).to_markdown(index=False),
    ]
    (OUT / "report.md").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    return summary


if __name__ == "__main__":
    main()
