# 6 · Weekly warehouse KPI pipeline

**Business question:** every Monday someone spends an hour copying numbers from three exports into a KPI workbook. Can that run by itself, reliably enough that management trusts it?

This is the unglamorous automation that saves real hours. The interesting part is not the arithmetic but everything around it: what happens when a file is missing, when a run is repeated, or when someone needs to check last month's numbers.

## What it does

```
inbox/                          pipeline.py                         output/Weekly KPIs.xlsx
  Outbound lines W47.xlsx  ─┐    1. find this week's files            one row per week, rerun-safe
  Inbound performance ...   ├─►  2. validate (columns, 5 days)   ─►  status/2026-W47.json
  Not delivered W47.csv    ─┘    3. compute KPIs + target flags       archive/2026-W47/  (inputs moved)
                                 4. write, archive, log               logs/2026-11-27.log
```

| KPI | Definition | Target |
|---|---|---|
| On-time rate | Lines shipped on time / order lines | ≥ 95% |
| Not-delivered rate | Lines not delivered / order lines | ≤ 0.2% |
| Scans per hour | Inbound scans / hours, also per team | ≥ 22 |

![Weekly KPI trend](../docs/img/kpi_trend.png)

## Built for unattended runs

- **Handles messy exports:** the inbound export has title rows above the header; the reader finds the header itself. The CSV uses `;` and decimal commas, as Belgian Excel exports do.
- **Idempotent:** a week that is already done is skipped; `--force` recomputes and replaces the row instead of duplicating it.
- **Fails loudly:** a missing or incomplete file writes an error status and exits with code 1, so the scheduler (cron, Task Scheduler) can send an alert.
- **Traceable:** inputs are archived per week, every run is logged, and the status file says what happened.
- **`--dry-run`** computes and shows everything without writing or moving files, for testing changes safely.

## Run

```bash
python -m ops_kpi_pipeline.pipeline --year 2026 --week 47 --demo --dry-run
python -m ops_kpi_pipeline.pipeline --year 2026 --week 47
```

`--demo` generates sample exports for the week. In production, the WMS drops the exports in the inbox and a scheduled task runs the pipeline on Monday morning.
