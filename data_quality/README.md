# 3 · Master data quality pipeline

**Business question:** can we trust our product master and our return reason codes enough to automate on top of them?

Forecasts, replenishment and AI agents are only as good as the master data underneath. A wrong GTIN blocks a delivery at the pharmacy; a missing batch number on a return makes a recall impossible to trace.

## What it does

- **Rules live in `rules.yaml`**, readable by the business data owner. No code change is needed to add a rule.
- Supported checks: `not_null`, `unique`, `regex`, `range`, `allowed_values`, `foreign_key`, `gtin_checksum` (EAN-13 check digit) and `required_if` (e.g. a remark is mandatory for reason code `OTHER`).
- Each rule has a severity. The **quality score** weights critical issues three times as heavily as minor ones.
- The weekly run writes a report with the issues to fix, the affected keys and the trend over time.
- **Exit code 2 when there are critical issues**, so a scheduler or CI job can alert the data owner automatically. `--dry-run` skips writing history.

## Example output (synthetic data with injected errors)

| Table | Rule | Check | Severity | Failed |
|---|---|---|---|---|
| returns | R06 | batch not null | critical | 4/400 |
| products | P02 | SKU unique | critical | 2/31 |
| products | P05 | GTIN check digit | critical | 1/31 |
| products | P07 | supplier exists | critical | 1/31 |
| returns | R04 | remark required for OTHER/TEMP | major | 34/400 |
| returns | R03 | valid reason code | major | 6/400 |

![Master data issues by rule](../docs/img/data_quality.png)

## Run

```bash
python -m data_quality.run            # writes output/report.md, findings.csv, history.csv
python -m data_quality.run --dry-run  # same, without updating the history
```

## In a real organisation

Point the loader at the ERP export, give every table a data owner, and review the score in the weekly operations meeting. Rules that fail every week usually point to a missing validation in the ERP screen itself, which is the real fix.
