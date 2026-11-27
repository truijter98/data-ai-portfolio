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
