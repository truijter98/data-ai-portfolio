# 1 · Demand forecasting, min-max replenishment & inbound workload

**Business question:** how much stock does a pharmaceutical wholesaler need to hold to reach a 97% service level, and what does a better forecast save?

## What it does

| Step | File | Output |
|---|---|---|
| Rolling backtest of three models (seasonal naive, 8-week moving average, gradient boosting with lag, seasonality and promo features) | `models.py` | WAPE and bias per model |
| Safety stock, reorder point (min) and order-up-to level (max) per SKU, rounded to the supplier MOQ | `inventory.py` | `output/replenishment_plan.csv` |
| 26-week simulation of both replenishment policies on unseen demand | `inventory.py` | average stock, fill rate, stockout weeks |
| Receiving workload per day from open purchase orders, converted to FTE | `inbound.py` | `output/inbound_workload.csv` |

![12-week forecast with 80% interval](../docs/img/forecast_interval.png)

![Forecast error by model](../docs/img/forecast_accuracy.png)

## Results (synthetic data, 30 SKUs, 3 years of weekly sales)

| Model | WAPE | Bias |
|---|---|---|
| Gradient boosting | **13.5%** | +0.8% |
| Seasonal naive | 16.9% | −4.6% |
| Moving average | 18.1% | +2.4% |

- **EUR 16k less safety stock** at the same 97% service level, purely from the lower forecast error.
- In the simulation, the ML policy holds **19% less stock** while the fill rate goes from 99.7% to 100%.

## More than a point forecast

| Extra | File | What it adds |
|---|---|---|
| ABC/XYZ segmentation | `abc_xyz.py` | Value (ABC) × demand variability (XYZ), with a service level and replenishment policy per segment |
| Forecast intervals | `models.py` → `interval_forecast` | 80% interval from out-of-sample errors; about 75% of actual weeks fall inside it |

![ABC/XYZ matrix](../docs/img/abc_xyz.png)

![Stock simulation](../docs/img/inventory_simulation.png)

In the flu season the moving average reacts too late and runs out of stock; the ML forecast sees the season coming.

## Why it matters in a real organisation

- Safety stock is driven by forecast *error*, not by the forecast itself. Measuring the error per SKU is the lever.
- Min-max parameters are usually set once and never revisited. Recomputing them weekly from the forecast keeps them aligned with seasonality (flu season, allergy season).
- The same forecast drives inbound planning: the warehouse knows days in advance how many people it needs at receiving.

## Run

```bash
python -m forecasting.run
```

The full report is written to `forecasting/output/report.md`.
