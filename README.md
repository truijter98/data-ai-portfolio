# Data & AI portfolio — supply chain, governance and agents

Eleven working projects, most of them around one fictional company, **PharmaDistrib**, a pharmaceutical wholesaler. They show how I approach data and AI in a regulated supply chain: start from the business question, measure against a baseline, keep humans in charge of decisions, and document everything so others can check it.

All data is synthetic or fictional. The projects are rewritten versions of patterns I built in practice, without any employer code, names or figures.

![Churn by region](docs/img/customer_churn_region.png)

**Look first:** [notebook: machine learning per drugstore](notebooks/01_customer_segments_and_churn.ipynb) · [notebook: forecasting walkthrough](notebooks/02_forecasting_walkthrough.ipynb) · [store insights: the report a shop owner gets](store_insights/) · interactive dashboard in [`docs/index.html`](docs/index.html)

## Projects

| # | Project | Business question | Highlights |
|---|---|---|---|
| 1 | [Demand forecasting & replenishment](forecasting/) | How much stock do we need for a 97% service level? | Gradient boosting beats naive forecasts (WAPE 13.5% vs 18.1%), **EUR 16k less safety stock**, forecast intervals, ABC/XYZ, min-max advice, inbound FTE planning |
| 2 | [AI governance & EU AI Act](ai_governance/) | How do we use AI responsibly in a GDP environment? | AI register, rule-based risk classification, validation framework with release decision |
| 3 | [Master data quality](data_quality/) | Can we trust the data we automate on? | Rules in YAML, GTIN check digits, weighted quality score, scheduler-friendly exit codes |
| 4 | [AI procurement agent](procurement_agent/) | Can an agent prepare weekly purchasing without ordering on its own? | Claude tool use, guardrails in code, approval thresholds, audit log, supplier scorecard |
| 5 | [Compliance advisor & regulatory scan](compliance_advisor/) | How do we keep up with regulation and answer questions with sources? | RAG with scope check and refusal, 9/9 validation tests, weekly scan that maps changes to SOPs |
| 6 | [Warehouse KPI pipeline](ops_kpi_pipeline/) | Can the Monday KPI routine run by itself? | Messy Excel exports, idempotent runs, archive, logs, loud failures |
| 7 | [Social media automation](social_media_bot/) | Can a content account run without posting mistakes? | Fact-sheet check on every number, duplicates, limits, kill switch, approval queue |
| 9 | [Customer analytics per store](customer_analytics/) | Which stores are alike, which will leave, what is each worth? | K-means store segments, churn model (AUC 0.71, 3.2× lift), call list by expected loss, cost-to-serve, assortment gaps |
| 10 | [Store insights per drugstore](store_insights/) | Can till and purchase data become a report each shop owner trusts and uses? | Two POS formats into a SQL star schema, three layers (analysis, forecast, order advice), privacy by design, model comparison with fallback, 26-week replay, text checked against the numbers |
| 11 | [One source of truth: dbt + Cube](metrics_layer/) | Sales says ARR is 3.5 million, finance says 3.2. Who is right? | dbt project with 40 tests, Cube semantic layer with 24 defined metrics and access rules, generated metric dictionary, 16 checks that every group gets the same number |
| 8 | [Swing trading research](swing_trading/) | Do LLM agents improve a trading strategy, honestly measured? | Random-filter benchmark, costs, risk layer, agents may only veto |

## Recurring principles

1. **Baseline first.** Every model is compared with a naive or random alternative (projects 1, 8, 9 and 10).
2. **AI proposes, code checks, people decide.** Guardrails live in code, not only in prompts (projects 4, 5, 7, 8, 10).
3. **Validated before use.** Requirements traced to tests, with a release conclusion (projects 2 and 5); metric definitions checked against the warehouse (project 11).
4. **Built to run unattended.** Dry runs, idempotency, logs and alerts (projects 3, 5, 6).
5. **Costs are part of the design.** Cheap models where possible, budgets and alerts, transaction costs in backtests.

## About me

I combine a background in English language and literature with hands-on data and AI work in pharmaceutical logistics. That mix shows in this repo: the code works, but the READMEs, validation reports and governance documents matter just as much, because AI in a regulated environment only succeeds when people understand and trust it. Writing clear prompts, procedures and explanations for non-technical colleagues is a large part of the job.

Related repositories: [adverse-event-triage](https://github.com/truijter98/adverse-event-triage) · [drug-supply-signals](https://github.com/truijter98/drug-supply-signals) · [Deliveries-analyse](https://github.com/truijter98/Deliveries-analyse)

## Run it

```bash
pip install -r requirements.txt
pytest                                   # 26 tests across all projects
python -m forecasting.run
python -m ai_governance.classifier
python -m data_quality.run --dry-run
python -m procurement_agent.agent --offline
python -m compliance_advisor.validate
python -m compliance_advisor.scan --today 2026-11-30
python -m ops_kpi_pipeline.pipeline --year 2026 --week 47 --demo --dry-run
python -m social_media_bot.pipeline --today 2026-11-27
python -m swing_trading.backtest
python -m customer_analytics.run
python -m store_insights.run
python -m metrics_layer.generate && (cd metrics_layer && dbt build --profiles-dir .)
python -m viz.make_charts                # regenerate every chart in docs/img
python -m viz.dashboard                  # regenerate the interactive dashboard
```

Everything runs without an API key. With `ANTHROPIC_API_KEY` set, projects 4, 5, 7 and 8 use Claude instead of their rule-based fallback.
