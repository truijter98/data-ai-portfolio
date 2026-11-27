# 10 · Store insights: analysis, forecast and order advice per store

**Business question:** a wholesaler sees what every drugstore buys, and the store's till knows what it sells. Can those two be turned into a report that helps each shop owner run the store, and that the owner actually trusts?

The product has three layers. Each one builds on the previous: without reliable data in layer 1, a forecast or an order advice is not worth much.

| Layer | What the shop owner gets | How it is made |
|---|---|---|
| 1 · Analysis | Revenue and margin against last year, fast movers, shelf warmers, sales missed through empty shelves, comparison with similar stores | SQL on a star schema. No model. |
| 2 · Forecast | Expected sales for the next four weeks per category, with the main reason for each change | A small statistical model per store with a seasonal profile shared across stores |
| 3 · Advice | An order list per product, and what not to reorder | Fixed rules on top of the forecast. No AI. |
| Text | A few sentences in plain language at the top of each page | A template or a language model; every number is checked against the calculation |

The report goes out every two weeks, with a separate year overview once a year.

![Store report, analysis page](../docs/img/store_report_analysis.png)

The full example report is [`docs/store_report.html`](../docs/store_report.html) (interactive, four pages).

## How the data flows

```
Till exports, two POS formats          pipeline.py                              SQLite star schema (sql/schema.sql)
  ST01_pos_export.csv  ──┐   bronze  read as delivered, one adapter per POS     dim_store · dim_product · dim_date · dim_promo
  ST02_pos_export.csv  ──┼─► silver  duplicates out, returns netted,        ──► fact_sales · fact_deliveries
  ...  (24 stores)       │           EAN matched, missing days flagged          load_rejects · load_alerts
Wholesaler deliveries  ──┘   gold    facts and dimensions, weekly view          v_sales_weekly
```

The load is checked every run, on 658,000 raw rows:

| Check | Result |
|---|---|
| Rows delivered twice | 630 removed |
| Return lines | 1,582 netted against the sale |
| Unknown EAN codes (the store's own articles) | 960 rows to a reject list, not silently dropped |
| Store-days without an export | 1, raised as an alert |
| Revenue raw = revenue loaded + rejected | Reconciled to the cent |

The key figures for layer 1 are plain SQL with CTEs and window functions (`sql/`): period against last year, ranking of movers, weeks of stock, and a median over the peer group.

## Privacy by design

- **A store only sees itself.** Every report query runs through `StoreView`, which always filters on one store.
- **Other stores appear only as a group.** The comparison with similar stores returns a median, and only when the group has at least five stores. Smaller groups return nothing.
- **No customer or staff data.** The pipeline works on articles per day, not on receipts or people.
- **The language model sees only the calculated figures of that one store**, and its text is rejected when it contains a number that is not in the calculation.

The agreements behind this (purpose, who sees what, retention, training on pooled data) are in [`docs/operating_model.md`](docs/operating_model.md), together with the workflows and roles.

## Layer 2: which forecast, honestly compared

The pilot question was: one model per store, or one model for all stores? Both were trained up to a year ago and scored on the last twelve months, against the rule every shop owner already uses: "same week last year".

![Forecast variants](../docs/img/store_forecast_variants.png)

- **The simple per-store model wins** (WAPE 8.8% against 18.8% for the naive rule and 10.0% for a pooled gradient boosting model). It estimates only the store's own level; the seasonal shape and the promotion effect are learned from all stores together.
- **A trend term was tested and made it worse** (9.1%), so it is switched off.
- **A new store needs eight weeks of data, not two years:** with the seasonal profile learned from the other stores only, a store with eight weeks of history gets the same accuracy (8.8%).
- **Automatic fallback:** when a store's model scores worse than "same week last year", that store falls back to the simple rule. Here that happens for 0 of 24 stores.

![Store report, forecast page](../docs/img/store_report_forecast.png)

## Layer 3: does the advice help?

The order rule is deliberately simple and explainable: expected sales for the next 16 days (two weeks plus delivery time), plus a safety margin, minus stock, rounded up to whole cases. Slow movers get a fixed rule instead of a model: keep two on the shelf.

To test it, the last 26 weeks were replayed with the same customer demand, which the data generator knows and the pipeline never sees.

![Order advice replay](../docs/img/store_advice_replay.png)

![Lines placed versus lost demand](../docs/img/store_lines_vs_lost.png)

- **Better quantities help a little:** lost demand goes from 2.46% to 1.81%, with 15% less stock.
- **A complete list helps most:** when no order line is forgotten, lost demand drops to 0.20%, still with 8% less stock than today.
- **So the product's value is the routine, not the algorithm.** A complete, ready-to-send order list every week matters more than a better forecast. That is a different conclusion than "we need better AI", and it changes what to build first.

![Store report, advice page](../docs/img/store_report_advice.png)

## Honest limits

- **Synthetic data.** The generator gives all stores the same seasonal shape with a store-specific strength, which favours the shared-profile model. It also makes stores forget order lines; the replay shows the method can separate the effect of quantity from the effect of completeness, not that real stores behave this way. A pilot on real data has to repeat both tests.
- **Sales are not demand.** The models learn from what was sold, and an empty shelf sells nothing. The estimate of missed sales (within 6% of the true total, correlation 0.99 across stores) could be used to correct this.
- **The replay reuses the real sales history for its forecasts**, not the history that would have existed had the advice been followed.
- **Part of the purchases goes elsewhere.** Stores buy 60 to 100% through the wholesaler. The order advice is only reliable when the till also reports stock.

## Run

```bash
python -m store_insights.pipeline        # load, clean, check, build the star schema
python -m store_insights.run             # model comparison, replay, example report in docs/store_report.html
python -m store_insights.run --store ST12
```

Set `ANTHROPIC_API_KEY` and `STORE_INSIGHTS_USE_LLM=1` to let Claude (`claude-haiku-5-5`) write the short texts. Without it, templates are used. The number check is the same in both cases.

## Governance

Registered as AI-007 in the AI register (project 2): limited risk, advisory, text generated by a language model and marked as such in the report.
