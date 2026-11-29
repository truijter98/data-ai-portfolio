# Data & AI portfolio

I lead data and AI at a pharmaceutical wholesaler. This portfolio shows how I work: start from a business question, compare with a simple baseline, let code check what AI produces, and write it up so a non-technical colleague can follow.

Most projects are based on real projects from my work. I rebuilt each one from scratch for this portfolio, on made-up data for a fictional company, **PharmaDistrib**. No employer code, names or figures are used.

## Start here

Three things you can open without installing anything.

<table>
<tr>
<td width="33%" valign="top">
<a href="https://truijter98.github.io/data-ai-portfolio/"><img src="docs/img/forecast_interval.png" alt="Forecast with uncertainty band"></a>
<br><b><a href="https://truijter98.github.io/data-ai-portfolio/">Interactive dashboard</a></b>
<br>Forecasts, customers and data quality on one page. Opens in your browser.
</td>
<td width="33%" valign="top">
<a href="https://truijter98.github.io/data-ai-portfolio/store_report.html"><img src="docs/img/store_report_advice.png" alt="Order advice for one store"></a>
<br><b><a href="https://truijter98.github.io/data-ai-portfolio/store_report.html">The report a shop owner gets</a></b>
<br>Sales analysis, forecast and order advice for one drugstore, in plain language.
</td>
<td width="33%" valign="top">
<a href="metrics_layer/"><img src="docs/img/metrics_arr_bridge.png" alt="ARR and the monthly bridge"></a>
<br><b><a href="metrics_layer/">One source of truth</a></b>
<br>Sales says ARR is 3.5 million, finance says 3.2. A dbt and Cube project that shows why, and settles it.
</td>
</tr>
</table>

## Projects

Each project answers one business question. Every folder has its own README with the result, the method and the limits.

### Numbers people can trust

| Project | Question | Result |
|---|---|---|
| [One source of truth: dbt + Cube](metrics_layer/) | Two teams report a different ARR. Who is right? | Both, and the gap is explained to the euro. 40 tests, 24 defined metrics, access rules per team |
| [Master data quality](data_quality/) | Can we trust the data we automate on? | Rules a business user can read, one quality score, and a run that fails loudly |
| [Warehouse KPI pipeline](ops_kpi_pipeline/) | Can the Monday KPI routine run by itself? | Messy Excel exports in, checked KPIs out, safe to run twice |

### Forecasts and customers

| Project | Question | Result |
|---|---|---|
| [Demand forecasting & replenishment](forecasting/) | How much stock do we need for a 97% service level? | Forecast error of 13.5% against 18.1% for the simple method, and EUR 16k less safety stock |
| [Customer analytics per store](customer_analytics/) | Which stores are alike, which will leave, what is each worth? | Store segments, a churn model that finds leavers 3.2 times better than chance, a call list for account managers |
| [Store insights per drugstore](store_insights/) | Can till data become a report a shop owner trusts and uses? | Analysis, forecast and order advice per store. In a 26-week replay, lost demand falls from 2.46% to 0.20% when the advice is followed in full |

### AI with checks

| Project | Question | Result |
|---|---|---|
| [AI procurement agent](procurement_agent/) | Can an agent prepare weekly purchasing without ordering on its own? | The agent proposes, code checks quotes, quantities and approval limits, a person approves |
| [Compliance advisor & regulatory scan](compliance_advisor/) | How do we keep up with regulation and answer with sources? | Answers only from its own sources, refuses questions outside its scope, passes 9 of 9 validation tests |
| [AI governance & EU AI Act](ai_governance/) | How do we use AI responsibly in a regulated company? | An AI register, risk classes set by rules, and a validation step before release |
| [Social media automation](social_media_bot/) | Can a content account run without posting mistakes? | Every number is checked against a fact sheet, and a person approves the queue |

### Side project

| Project | Question | Result |
|---|---|---|
| [Swing trading research](swing_trading/) | Do AI agents improve a trading strategy when measured fairly? | Tested against a random filter with costs included. Agents may only veto |

## Walkthroughs

Two notebooks that explain the reasoning step by step, with the output already in them.

- [Machine learning per drugstore: segments and churn](notebooks/01_customer_segments_and_churn.ipynb)
- [Forecasting, from baseline to model](notebooks/02_forecasting_walkthrough.ipynb)

## How I work

1. **Baseline first.** Every model is compared with a simple or random alternative. If it does not beat that, it does not ship.
2. **AI proposes, code checks, people decide.** The rules live in code, not only in a prompt.
3. **Tested before use.** Requirements are traced to tests, and metric definitions are checked against the source.
4. **Built to run unattended.** Dry runs, logs, and failures that are hard to miss.
5. **Limits stated.** Each README says what the project does not prove.

## About me

I combine a background in English language and literature with hands-on data and AI work in pharmaceutical logistics. That mix shows here: the code works, but the READMEs, validation reports and governance documents matter just as much. AI in a regulated company only succeeds when people understand it and trust it, so writing clear explanations for non-technical colleagues is a large part of the job.

Related repositories: [adverse-event-triage](https://github.com/truijter98/adverse-event-triage) · [drug-supply-signals](https://github.com/truijter98/drug-supply-signals) · [Deliveries-analyse](https://github.com/truijter98/Deliveries-analyse)

## Run it yourself

<details>
<summary>Commands for every project</summary>

```bash
pip install -r requirements.txt
pytest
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
python -m viz.make_charts
python -m viz.dashboard
```

Everything runs without an API key. With `ANTHROPIC_API_KEY` set, the agent projects use Claude instead of their rule-based fallback. `pytest` runs 26 tests across all projects.

</details>
