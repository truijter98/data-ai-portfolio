# 11 · One source of truth: dbt, Cube and Metabase for a SaaS company

**Business question:** sales says ARR is 3.5 million, finance says 3.2. Who is right, and how do you make sure the question never comes up again?

A fast-growing company usually has a warehouse, some transformations and a pile of one-off dashboards, each with its own idea of what "ARR" or "win rate" means. This project shows the fix on a small scale, in a common modern stack: **dbt** for transformations and tests, **Cube** as the semantic layer where every metric is defined once, and a BI tool such as **Metabase** that can only ask Cube.

The company is fictional (a B2B SaaS with subscriptions in EUR, GBP and USD) and so is all data.

![ARR and bridge](../docs/img/metrics_arr_bridge.png)

## How it fits together

```
Sources (raw)                dbt                                   Cube (semantic layer)            BI
  CRM accounts, opps    ──►  staging   clean, dedupe, plan FX  ──►  cubes   one definition per  ──► Metabase, via Cube's
  marketing touches          marts     dim_account                          metric, with owner       SQL API: one connection
  billing subscriptions                fct_arr_monthly              views   revenue · pipeline ·     per group
  invoices · usage                     fct_pipeline · usage ·               usage · receivables
                                       invoices                     access  who sees which view,
                             40 tests on every build                        member and row
```

## What is in it

| Part | Where | What it shows |
|---|---|---|
| dbt project | `models/`, `tests/`, `seeds/` | 13 models in three layers, 40 tests, written with dbt's cross-database macros |
| Semantic layer | `cube/model/` | 5 cubes, 4 views, 24 metrics with a definition and an owner |
| Access rules | `cube/model/views/views.yml`, [`docs/access_model.md`](docs/access_model.md) | Who sees customer names, invoices and which rows |
| Metric dictionary | [`docs/metric_dictionary.md`](docs/metric_dictionary.md) | Generated from the Cube model, so the documentation cannot drift from the definition |
| Proof | `verify_semantic_layer.py`, [`docs/verification_output.txt`](docs/verification_output.txt) | The semantic layer and the warehouse give the same number, for every group |

## The definitions that usually cause the arguments

| Metric | Decision taken here |
|---|---|
| ARR | Subscriptions active on the last day of the month × 12, at **fixed plan FX rates**, so a currency swing is not reported as growth |
| ARR bridge | New, expansion, contraction and churn per month. A test fails the build when opening + movements ≠ closing |
| Net revenue retention | Today's ARR from the customers of 12 months ago ÷ their ARR then. Customers won since are excluded |
| Win rate | Won ÷ closed. Open opportunities are left out, otherwise the rate drops whenever sales has a good month of prospecting |
| Attribution | First touch is the default, last touch sits next to it, and the two are never mixed in one number |
| Signed, not started | Not ARR until the start date. It belongs in a separate "contracted ARR" number, which this demo does not model |
| Test accounts | Removed once, in `dim_account`. A test proves none reach a mart |

Those last two rows answer the opening question. Adding up every open subscription in the raw billing table gives **EUR 3.47 million**. That number includes twelve internal test accounts (EUR 144k) and seven contracts that are signed but start next month (EUR 90k). The mart reports **EUR 3.24 million**, and a test in this repo checks that the three parts add up exactly.

## What the tests caught while building this

The first build failed. Marketing's channel names are typed by hand ("Paid search", "PAID SEARCH", "paid_search"), so they are mapped to one list. My mapping table had spellings that became identical after trimming and lower-casing, which silently **duplicated 1,373 marketing touches** in the join. The uniqueness test on the staging model stopped the build. The fix was a normalised mapping, plus a uniqueness test on the mapping itself so it cannot come back.

That is the argument for tests in one example: nothing looked wrong, and attribution would have been inflated.

## Same number everywhere, tested

`verify_semantic_layer.py` asks Cube the same questions as different groups, through the REST API and through the SQL API (the Postgres protocol a BI tool uses), and compares each answer with a direct query on the warehouse:

```
OK   ARR, latest month, asked as finance                         3,238,917.37       3,238,917.37
OK   ARR, latest month, asked as gtm                             3,238,917.37       3,238,917.37
OK   Net revenue retention                                             0.9264             0.9264
OK   Bridge: opening + net new = closing                         3,238,917.37       3,238,917.37
OK   Row-level: regional sales (GB) sees only GB pipeline        4,980,369.79       4,980,369.79
OK   Receivables asked as gtm: nothing returned                          True               True
OK   SQL API with a wrong password: refused                           refused            refused
...
All checks passed: one definition, one number.
```

All 16 checks pass with Cube 1.8 on the DuckDB build.

## What I ran, and what I did not

- **Ran:** dbt 1.12 on DuckDB (every build in CI), Cube 1.8 on the same DuckDB file, REST API and SQL API.
- **Did not run:** BigQuery. The SQL uses dbt's cross-database macros and a `bigquery` target is in `profiles.yml`, but it has not been executed there; expect small dialect fixes.
- **Did not run:** Metabase. `docker-compose.yml` starts Cube and Metabase together, and Metabase connects to Cube as a PostgreSQL database (host `cube`, port 15432, user = group name). I tested that path with a Postgres client, not with Metabase itself.

## Run

```bash
python -m metrics_layer.generate                     # raw tables into metrics_layer/warehouse.duckdb
cd metrics_layer && dbt build --profiles-dir .       # 13 models, 40 tests
python -m metrics_layer.build_dictionary             # regenerate the metric dictionary

# semantic layer (needs Node)
npm install @cubejs-backend/server @cubejs-backend/duckdb-driver
cd metrics_layer/cube && CUBEJS_DB_TYPE=duckdb CUBEJS_DB_DUCKDB_DATABASE_PATH=../warehouse.duckdb \
  CUBEJS_API_SECRET=local-demo-secret CUBEJS_SQL_PASSWORD=local-demo-password CUBEJS_PG_SQL_PORT=15432 \
  CUBEJS_DEV_MODE=true CUBEJS_CACHE_AND_QUEUE_DRIVER=memory npx cubejs-server
python metrics_layer/verify_semantic_layer.py
```
