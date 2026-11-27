from __future__ import annotations

import json
import os

import pandas as pd

from swing_trading.backtest import Config, run, synthetic_prices

MODEL = os.environ.get("SWING_AGENT_MODEL", "claude-sonnet-5-5")

REVIEW_PROMPT = """You review swing trade candidates produced by a rule-based scanner.
You may only REMOVE candidates, never add or change them. Remove a candidate only with a concrete reason
(e.g. earnings within 3 days, major negative news, extreme volatility). Return JSON: {"keep": [tickers], "removed": {ticker: reason}}."""


def volatility_reviewer(max_rsi: float = 5.0):
    def review(day: pd.Timestamp, candidates: list[dict]) -> list[str]:
        return [c["ticker"] for c in candidates if c["rsi2"] <= max_rsi]

    return review


def llm_reviewer():
    import anthropic

    client = anthropic.Anthropic()

    def review(day: pd.Timestamp, candidates: list[dict]) -> list[str]:
        msg = f"Date: {day.date()}\nCandidates: {json.dumps(candidates)}"
        resp = client.messages.create(model=MODEL, max_tokens=600, system=REVIEW_PROMPT, messages=[{"role": "user", "content": msg}])
        text = "".join(b.text for b in resp.content if b.type == "text")
        try:
            return json.loads(text[text.index("{") : text.rindex("}") + 1]).get("keep", [])
        except ValueError:
            return [c["ticker"] for c in candidates]

    return review


def main() -> pd.DataFrame:
    prices = synthetic_prices()
    reviewer = llm_reviewer() if os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("SWING_USE_LLM") else volatility_reviewer()
    rows = {
        "Rules only": run(prices, Config())["metrics"],
        "Rules + reviewer (veto only)": run(prices, Config(), reviewer=reviewer)["metrics"],
    }
    table = pd.DataFrame(rows).T
    print(table.to_markdown())
    return table


if __name__ == "__main__":
    main()
