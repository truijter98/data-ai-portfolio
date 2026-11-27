from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from store_insights import pipeline, pos_data, report
from store_insights.advice import replay
from store_insights.analysis import wallet_share
from store_insights.forecast import evaluate, load_panel

OUT = Path(__file__).parent / "output"
EXAMPLE_STORE = "ST06"


def replay_summary(data: pos_data.StoreData, p) -> pd.DataFrame:
    same = replay(data, p)
    weekly = replay(data, p, complete=True)
    out = same.copy()
    out["lost_revenue_weekly"] = weekly.lost_revenue_advice
    out["lost_pct_weekly"] = weekly.lost_pct_advice
    out["stock_value_weekly"] = weekly.stock_value_advice
    return out


def totals(r: pd.DataFrame) -> pd.DataFrame:
    w = r.demand_units / r.demand_units.sum()
    return pd.DataFrame(
        {
            "lost_sales_pct_of_demand": [(r.lost_pct_own * w).sum(), (r.lost_pct_advice * w).sum(), (r.lost_pct_weekly * w).sum()],
            "missed_revenue_eur": [r.lost_revenue_own.sum(), r.lost_revenue_advice.sum(), r.lost_revenue_weekly.sum()],
            "average_stock_eur": [r.stock_value_own.sum(), r.stock_value_advice.sum(), r.stock_value_weekly.sum()],
        },
        index=["Own ordering", "Advice quantities, same lines forgotten", "Advice, complete list every week"],
    ).round(2)


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="Store insights: pipeline, model evaluation, example report")
    parser.add_argument("--store", default=EXAMPLE_STORE)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args(argv)

    db_path, checks = pipeline.run(force=args.rebuild)
    con = pipeline.connect()
    data = pos_data.load()
    p = load_panel(con)
    scores = evaluate(p)
    r = replay_summary(data, p)
    row = r.loc[args.store].to_dict()
    path = report.write(con, p, args.store, wape=float(scores.loc[args.store, "store_model"]), use_fallback=bool(scores.loc[args.store, "fallback_to_last_year"]), replay_row=row)

    OUT.mkdir(exist_ok=True)
    scores.to_csv(OUT / "forecast_scores_per_store.csv")
    r.to_csv(OUT / "advice_replay_per_store.csv")
    summary = [
        "# Store insights — results (synthetic data)",
        "",
        "## Pipeline checks",
        "",
        "\n".join(f"- {k}: {v}" for k, v in checks.items()) if checks else "- gold layer already built (use --rebuild to rerun the load)",
        "",
        "## Forecast error per variant (WAPE, 52 weeks, 4 weeks ahead, per store and category)",
        "",
        scores.drop(columns="fallback_to_last_year").mean().rename("mean WAPE over stores").round(4).to_markdown(),
        "",
        f"Stores where the model is worse than 'same week last year' and falls back: {int(scores.fallback_to_last_year.sum())} of {len(scores)}.",
        "",
        "## Order advice replayed over 26 weeks, all stores",
        "",
        totals(r).to_markdown(),
        "",
        "## Share of deliveries through the wholesaler (internal view)",
        "",
        wallet_share(con).head(5).to_markdown(index=False),
        "",
        f"Example report: {path.name} ({args.store})",
    ]
    text = "\n".join(summary) + "\n"
    (OUT / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    return {"scores": scores, "replay": r, "report": path}


if __name__ == "__main__":
    main()
