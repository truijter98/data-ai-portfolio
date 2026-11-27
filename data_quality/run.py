from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import yaml

from data_quality.checks import quality_score, run_checks
from data_quality.sample_data import dirty_products, returns
from shared import pharmadistrib

HERE = Path(__file__).parent
OUT = HERE / "output"


def build_report(findings, score: float, history: pd.DataFrame) -> str:
    failed = [f for f in findings if f.failed_rows]
    lines = [
        f"# Master data quality — week {date.today().isocalendar().week} (PharmaDistrib, synthetic)",
        "",
        f"**Quality score: {score:.1%}** · rules checked: {len(findings)} · rules with issues: {len(failed)}",
        "",
        "## Issues to fix (critical first)",
        "",
        "| Table | Rule | Column | Check | Severity | Failed | Examples |",
        "|---|---|---|---|---|---|---|",
    ]
    order = {"critical": 0, "major": 1, "minor": 2}
    for f in sorted(failed, key=lambda f: (order[f.severity], -f.failed_rows)):
        lines.append(f"| {f.table} | {f.rule_id} | {f.column} | {f.check} | {f.severity} | {f.failed_rows}/{f.total_rows} | {', '.join(map(str, f.examples))} |")
    if len(history) > 1:
        lines += ["", "## Trend", "", history.tail(8).to_markdown(index=False)]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Weekly master data quality check")
    parser.add_argument("--dry-run", action="store_true", help="do not write history")
    args = parser.parse_args(argv)

    config = yaml.safe_load((HERE / "rules.yaml").read_text(encoding="utf-8"))
    products = dirty_products()
    tables = {"products": products, "suppliers": pharmadistrib.SUPPLIERS, "returns": returns(products)}
    findings = run_checks(tables, config)
    score = quality_score(findings)

    OUT.mkdir(exist_ok=True)
    hist_file = OUT / "history.csv"
    history = pd.read_csv(hist_file) if hist_file.exists() else pd.DataFrame(columns=["date", "score", "critical_issues"])
    critical = sum(f.failed_rows for f in findings if f.severity == "critical")
    row = pd.DataFrame([{"date": date.today().isoformat(), "score": round(score, 4), "critical_issues": critical}])
    history = pd.concat([history[history.date != row.date[0]], row], ignore_index=True)
    if not args.dry_run:
        history.to_csv(hist_file, index=False)

    report = build_report(findings, score, history)
    (OUT / "report.md").write_text(report, encoding="utf-8")
    pd.DataFrame([f.__dict__ | {"pass_rate": f.pass_rate} for f in findings]).to_csv(OUT / "findings.csv", index=False)
    print(report)
    return 2 if critical else 0


if __name__ == "__main__":
    sys.exit(main())
