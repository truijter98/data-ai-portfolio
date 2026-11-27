from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import pandas as pd
import yaml
from sklearn.metrics.pairwise import cosine_similarity

from compliance_advisor.advisor import DOMAIN_TERMS, ComplianceAdvisor

HERE = Path(__file__).parent
OUT = HERE / "output"
URGENT_WITHIN_DAYS = 90
IMPACT_THRESHOLD = 0.15


def load_changes(path: Path = HERE / "regulatory_changes.yaml") -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def affected_sops(advisor: ComplianceAdvisor, text: str) -> list[tuple[str, float]]:
    sims = cosine_similarity(advisor.vectorizer.transform([text]), advisor.matrix)[0]
    best: dict[str, float] = {}
    for chunk, s in zip(advisor.chunks, sims):
        if chunk.doc_id.startswith("SOP") and s >= IMPACT_THRESHOLD:
            best[chunk.doc_id] = max(best.get(chunk.doc_id, 0.0), float(s))
    return sorted(best.items(), key=lambda x: -x[1])


def urgency(change: dict, today: date) -> str:
    days = (pd.Timestamp(change["effective"]).date() - today).days
    return "Act now" if change.get("mandatory") and days <= URGENT_WITHIN_DAYS else "Can wait"


def scan(changes: list[dict], today: date, advisor: ComplianceAdvisor | None = None) -> pd.DataFrame:
    advisor = advisor or ComplianceAdvisor()
    rows = []
    for ch in changes:
        text = f"{ch['title']}. {ch['summary']}"
        sops = affected_sops(advisor, text) if DOMAIN_TERMS.search(text) else []
        if not sops:
            continue
        rows.append(
            {
                "change": ch["id"],
                "title": ch["title"],
                "source": ch["source"],
                "effective": ch["effective"],
                "urgency": urgency(ch, today),
                "affected_sops": ", ".join(s for s, _ in sops),
                "status": "awaiting QA review",
            }
        )
    return pd.DataFrame(rows, columns=["change", "title", "source", "effective", "urgency", "affected_sops", "status"])


def review_email(result: pd.DataFrame, today: date) -> str | None:
    if result.empty:
        return None
    lines = [
        f"Subject: Regulatory scan {today.isoformat()}: {len(result)} change(s) affect our SOPs",
        "",
        "Dear Quality team,",
        "",
        "This week's scan found the following changes that may affect our procedures. Please review and decide whether a change request (SOP 6.2) is needed.",
        "",
    ]
    for r in result.sort_values("urgency").itertuples():
        lines.append(f"- [{r.urgency}] {r.change} · {r.title} ({r.source}, effective {r.effective}) → {r.affected_sops}")
    lines += ["", "This overview was prepared automatically. The assessment and decision remain with QA and the Responsible Person."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> pd.DataFrame:
    parser = argparse.ArgumentParser(description="Weekly regulatory change scan")
    parser.add_argument("--today", default=date.today().isoformat())
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.today)

    result = scan(load_changes(), today)
    OUT.mkdir(exist_ok=True)
    log = OUT / "scan_log.csv"
    entry = pd.DataFrame([{"date": today.isoformat(), "changes_found": len(result), "act_now": int((result.urgency == "Act now").sum())}])
    pd.concat([pd.read_csv(log), entry]).drop_duplicates("date", keep="last").to_csv(log, index=False) if log.exists() else entry.to_csv(log, index=False)

    email = review_email(result, today)
    if email is None:
        print("No relevant changes this week. Nothing sent.")
    else:
        (OUT / f"review_{today.isoformat()}.txt").write_text(email, encoding="utf-8")
        print(email)
    return result


if __name__ == "__main__":
    main()
