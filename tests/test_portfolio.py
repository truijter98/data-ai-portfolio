from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
import yaml

from ai_governance.classifier import Risk, classify, load_registry
from compliance_advisor.advisor import REFUSAL, ComplianceAdvisor
from compliance_advisor.scan import load_changes, scan
from compliance_advisor.validate import CASES
from ai_governance.validation import run_suite
from data_quality.checks import gtin_valid, run_checks
from forecasting.inventory import min_max, safety_stock
from forecasting.models import seasonal_naive, wape
from ops_kpi_pipeline import pipeline as kpi
from ops_kpi_pipeline.sample_exports import make_exports
from procurement_agent.tools import Workspace
from shared import pharmadistrib
from social_media_bot.pipeline import Post, check
from swing_trading.backtest import Config, run, synthetic_prices


@pytest.fixture(scope="session")
def ds():
    return pharmadistrib.load()


def test_dataset_is_deterministic(ds):
    again = pharmadistrib.load()
    pd.testing.assert_frame_equal(ds.sales, again.sales)
    assert ds.products.gtin.map(gtin_valid).all()


def test_wape_and_seasonal_naive():
    assert wape(np.array([10.0, 10.0]), np.array([9.0, 11.0])) == pytest.approx(0.1)
    hist = pd.Series(range(104))
    assert seasonal_naive(hist, 2).tolist() == [52.0, 53.0]


def test_min_max_orders_in_moq_multiples():
    mm = min_max("X", weekly_forecast=100, error_std_weekly=20, lead_time_days=14, review_weeks=1, position=50, moq=48)
    assert mm.order_qty % 48 == 0 and mm.order_qty > 0
    assert safety_stock(20, 14) > safety_stock(20, 7)


def test_ai_act_classification():
    systems = {s["id"]: classify(s) for s in load_registry()}
    assert systems["AI-006"].risk is Risk.PROHIBITED
    assert systems["AI-005"].risk is Risk.HIGH
    assert systems["AI-001"].risk is Risk.MINIMAL


def test_data_quality_rules_catch_injected_errors(tmp_path):
    from data_quality.sample_data import dirty_products, returns

    config = yaml.safe_load(open("data_quality/rules.yaml", encoding="utf-8"))
    products = dirty_products()
    findings = {f.rule_id: f for f in run_checks({"products": products, "suppliers": pharmadistrib.SUPPLIERS, "returns": returns(products)}, config)}
    assert findings["P05"].failed_rows == 1
    assert findings["P07"].failed_rows == 1
    assert findings["R04"].failed_rows > 0


def test_procurement_guardrails(tmp_path, ds):
    ws = Workspace(dataset=ds, log_path=tmp_path / "audit.jsonl")
    sku = ds.products.sku.iloc[0]
    best = ws.compare_quotes(sku)[0]
    assert not ws.draft_purchase_order(sku, "S99", 100, "test")["ok"]
    assert not ws.draft_purchase_order(sku, best["supplier_id"], 7, "test")["ok"]
    assert not ws.draft_purchase_order(sku, best["supplier_id"], 10_000_000 // 100 * 100, "test")["ok"]
    assert (tmp_path / "audit.jsonl").read_text().count("po_rejected_by_guardrail") == 3


def test_compliance_advisor_validation_passes():
    advisor = ComplianceAdvisor()
    results = run_suite(advisor.answer, CASES, REFUSAL[:60])
    assert all(r.passed for r in results), [(r.case.id, r.failures) for r in results if not r.passed]


def test_regulatory_scan_filters_irrelevant_changes():
    result = scan(load_changes(), date(2026, 11, 30))
    assert "CH-2026-044" not in set(result.change)
    assert result.set_index("change").loc["CH-2026-041", "urgency"] == "Act now"


def test_kpi_pipeline_is_idempotent_and_fails_loudly(tmp_path):
    make_exports(tmp_path / "inbox", 2026, 47)
    first = kpi.run(2026, 47, base=tmp_path)
    assert first["status"] == "done"
    assert kpi.run(2026, 47, base=tmp_path)["status"] == "skipped"
    assert kpi.run(2026, 48, base=tmp_path)["status"] == "error"
    assert len(pd.read_excel(tmp_path / "output" / "Weekly KPIs.xlsx")) == 1


def test_social_post_with_invented_number_is_rejected():
    post = Post("1", "x", "post", "Ost struck out 14 batters", {"strikeouts": 11})
    assert any("14" in p for p in check(post, [], set(), {}))
    ok = Post("2", "x", "post", "Ost struck out 11 batters", {"strikeouts": 11})
    assert check(ok, [], set(), {}) == []


def test_trading_reviewer_can_only_remove_candidates():
    prices = {k: v.iloc[:600] for k, v in synthetic_prices(days=600).items()}
    seen = []

    def greedy(day, candidates):
        seen.extend(c["ticker"] for c in candidates)
        return ["NOT_A_TICKER", "T00", "T01"]

    trades = run(prices, Config(regime_filter=False), reviewer=greedy)["trades"]
    assert all(t.ticker in {"T00", "T01"} for t in trades)
    assert all(t.ticker in seen for t in trades)


def test_abc_xyz_covers_all_skus(ds):
    from forecasting.abc_xyz import classify, matrix

    c = classify(ds.sales, ds.products)
    assert matrix(c).values.sum() == len(ds.products)
    assert set(c.abc) <= set("ABC") and c[c.abc == "A"].value_eur.sum() > c[c.abc == "C"].value_eur.sum()


def test_interval_contains_point_forecast(ds):
    from forecasting.models import interval_forecast

    s = ds.sales[ds.sales.sku == ds.products.sku.iloc[0]].sort_values("week")
    fc = interval_forecast(s, 4)
    assert ((fc.lower <= fc.forecast) & (fc.forecast <= fc.upper)).all() and len(fc) == 4


def test_supplier_scorecard_ranks_unreliable_supplier_last(ds):
    from procurement_agent.scorecard import scorecard

    card = scorecard(ds)
    assert card.index[-1] == "S04" and card.loc["S04", "rating"] == "Improve"


@pytest.fixture(scope="session")
def customers():
    from shared.customers import load

    return load()


def test_churn_model_beats_naive_baseline(customers):
    from customer_analytics import models as m

    ev = m.evaluate_churn(m.churn_training_set(customers, snapshots=8), folds=3)
    assert ev.loc["logistic_regression", "roc_auc"] > ev.loc["baseline: days since last order", "roc_auc"]


def test_segments_and_assortment_gaps(customers):
    from customer_analytics import models as m
    from customer_analytics.features import snapshot_features

    f = snapshot_features(customers, customers.orders.date.max() + pd.Timedelta(days=1))
    stores = f[(f.type != "hospital") & (f.orders_26w > 0)]
    seg, profile, info = m.segment_stores(stores)
    assert 3 <= info["k"] <= 6 and seg.segment_name.notna().all()
    gaps = m.assortment_gaps(customers, seg)
    assert (gaps.peer_penetration >= 0.5).all() and (gaps.expected_weekly_revenue > 0).all()


@pytest.fixture(scope="session")
def store_env(tmp_path_factory):
    import sqlite3

    from store_insights import forecast, pipeline, pos_data

    db_path, checks = pipeline.run(tmp_path_factory.mktemp("store_insights"), force=True)
    con = sqlite3.connect(db_path)
    return {"con": con, "checks": checks, "data": pos_data.load(), "panel": forecast.load_panel(con)}


def test_store_pipeline_reconciles_and_reproduces_true_sales(store_env):
    checks, con, data = store_env["checks"], store_env["con"], store_env["data"]
    assert checks["reconciled"] and checks["duplicate_rows_removed"] == 630 and checks["missing_store_days"] == 1
    assert con.execute("SELECT COUNT(*) FROM load_rejects").fetchone()[0] == checks["rejected_rows"] > 0
    loaded = pd.read_sql_query("SELECT date, sku, units, stock_end FROM fact_sales WHERE store_id = 'ST02' ORDER BY date, sku", con)
    truth = data.daily[data.daily.store_id == "ST02"].sort_values(["date", "sku"])
    assert (loaded.units.to_numpy() == truth.units.to_numpy()).all()
    assert (loaded.stock_end.to_numpy() == truth.stock_end.to_numpy()).all()


def test_store_view_shows_peers_only_as_a_large_enough_group(store_env, monkeypatch):
    from store_insights import analysis

    view = analysis.StoreView(store_env["con"], "ST05")
    cats = view.categories()
    assert "store_id" not in cats.columns and (cats.peers.dropna() >= analysis.MIN_PEERS).all() and cats.peers.notna().any()
    monkeypatch.setattr(analysis, "MIN_PEERS", 99)
    assert view.categories().peer_median_growth_pct.isna().all()
    with pytest.raises(KeyError):
        analysis.StoreView(store_env["con"], "ST99")


def test_missed_sales_estimate_is_close_to_the_truth(store_env):
    from store_insights.analysis import StoreView

    data, con = store_env["data"], store_env["con"]
    sold = data.daily.units.to_numpy().reshape(data.demand.shape)
    true = (data.demand[:, -84:] - sold[:, -84:]).sum()
    estimate = sum(StoreView(con, s).lost_sales().lost_units.sum() for s in data.stores.store_id)
    assert abs(estimate / true - 1) < 0.15


def test_store_model_beats_same_week_last_year(store_env):
    from store_insights.forecast import evaluate

    scores = evaluate(store_env["panel"], cold_start=False)
    assert scores.store_model.mean() < 0.6 * scores.same_week_last_year.mean()
    assert (scores.fallback_to_last_year == (scores.store_model > scores.same_week_last_year)).all()


def test_forecast_reason_explains_the_direction_of_the_change():
    from store_insights.forecast import _reason

    assert "promotion that has ended" in _reason(-0.14, 0.05, -0.20, 0.02, np.array([51, 52]))
    assert "busier" in _reason(0.25, 0.22, 0.0, 0.02, np.array([51, 52]))
    assert _reason(0.01, 0.2, -0.15, 0.0, np.array([10])).startswith("Stable")


def test_order_rules_round_to_cases_and_keep_slow_movers_on_the_shelf():
    from store_insights.advice import order_quantities

    qty, fast = order_quantities(
        expected=np.array([100.0, 100.0, 0.4, 0.4]),
        stock=np.array([20.0, 400.0, 0.0, 5.0]),
        on_order=np.zeros(4),
        case=np.array([6, 6, 3, 3]),
        units_per_week=np.array([40.0, 40.0, 0.2, 0.2]),
    )
    assert fast.tolist() == [True, True, False, False]
    assert qty[0] % 6 == 0 and qty[0] >= 100 - 20
    assert qty.tolist()[1:] == [0, 3, 0]


def test_complete_order_list_cuts_lost_sales(store_env):
    from store_insights.advice import replay

    same = replay(store_env["data"], store_env["panel"], weeks=13)
    complete = replay(store_env["data"], store_env["panel"], weeks=13, complete=True)
    assert complete.lost_revenue_advice.sum() < 0.5 * same.lost_revenue_own.sum()
    assert same.lost_revenue_advice.sum() < same.lost_revenue_own.sum()


def test_summary_text_with_an_invented_number_is_rejected(store_env):
    from store_insights import narrative, report

    facts = report.collect(store_env["con"], store_env["panel"], "ST05")["facts"]
    for section, f in facts.items():
        assert narrative.verified(narrative.template(section, f), f)
    honest = lambda section, f: f"Revenue was {f['revenue']}, {f['growth']} against last year."
    invented = lambda section, f: f"Revenue was {f['revenue']}, and will grow 12.5% next month."
    assert narrative.brief("analysis", facts["analysis"], honest)[1].startswith("language model")
    text, source = narrative.brief("analysis", facts["analysis"], invented)
    assert "rejected" in source and text == narrative.template("analysis", facts["analysis"])


@pytest.fixture(scope="session")
def metrics_db():
    import subprocess
    import sys

    import duckdb

    from metrics_layer import generate

    generate.main()
    build = subprocess.run([sys.executable, "-m", "dbt.cli.main", "build", "--profiles-dir", "."], cwd="metrics_layer", capture_output=True, text=True)
    assert build.returncode == 0, build.stdout[-3000:]
    con = duckdb.connect(str(generate.DB), read_only=True)
    yield con
    con.close()


def test_metrics_layer_explains_the_gap_between_raw_and_reported_arr(metrics_db):
    value = lambda sql: metrics_db.execute(sql).fetchall()[0][0]
    raw = "from raw.billing_subscriptions s join reference.plan_fx_rates f using (currency) join staging.stg_crm__accounts a on a.account_id = s.account_id where s.ended_on is null"
    naive = value(f"select sum(s.mrr * f.eur_per_unit) * 12 {raw}")
    test_accounts = value(f"select sum(s.mrr * f.eur_per_unit) * 12 {raw} and a.is_test")
    not_started = value(f"select sum(s.mrr * f.eur_per_unit) * 12 {raw} and not a.is_test and s.started_on > date '2026-11-30'")
    reported = value("select sum(arr) from marts.fct_arr_monthly where is_latest_month")
    assert test_accounts == pytest.approx(12 * 999 * 12)
    assert naive - test_accounts - not_started == pytest.approx(reported, abs=0.01)
    assert naive > reported * 1.05


def test_metric_dictionary_lists_every_metric_and_its_audience():
    from metrics_layer import build_dictionary

    text = build_dictionary.main().read_text(encoding="utf-8")
    cubes, views = build_dictionary.load()
    for view in views:
        for measure in build_dictionary.members(view, cubes, "measures"):
            assert f"`{view['name']}.{measure['name']}`" in text
            assert measure.get("description") or measure["name"] in ("opportunities", "won_opportunities", "closed_opportunities", "active_seats", "interviews_per_active_account", "invoiced")
    assert text.count("Everyone else: no access") == len(views)
    assert "**finance**: everything" in text and "only rows where country equals the user's own country" in text
