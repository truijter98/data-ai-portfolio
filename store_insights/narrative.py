from __future__ import annotations

import os
import re

MODEL = os.environ.get("STORE_INSIGHTS_MODEL", "claude-haiku-5-5")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

TEMPLATES = {
    "analysis": (
        "Revenue in the last two weeks was {revenue}, {growth} compared with the same weeks last year. "
        "Strongest category: {best_category} ({best_growth}). Weakest: {worst_category} ({worst_growth}). "
        "{skus_out} products were out of stock at some point in the last {window}, which cost an estimated {lost_revenue} in sales."
    ),
    "forecast": (
        "For the next four weeks we expect {units_next} units, {change} compared with the last four weeks. "
        "The biggest change is in {category}: {category_change}. {reason}."
    ),
    "advice": (
        "Order {products_to_order} products this week, for {order_value} in total. "
        "{shelf_warmers} products have more than {stock_limit} of stock ({shelf_warmer_value} tied up): do not reorder them."
    ),
    "year": (
        "Over the last {window} revenue was {revenue_year}. The busiest week started on {best_week} ({best_week_revenue}); "
        "the quietest started on {worst_week} ({worst_week_revenue}). "
        "{seasonal_category} is your most seasonal category: its best four weeks sell {seasonal_ratio} times its weakest."
    ),
}

SYSTEM_PROMPT = """You write a short summary for the owner of a drugstore, in plain English, at most three sentences.
Use only the numbers in FACTS and write them exactly as given. Do not calculate, estimate or round anything yourself.
Do not give price advice, health or medical advice, and do not make promises about results."""


def numbers_in(text: str) -> set:
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def verified(text: str, facts: dict) -> bool:
    allowed = set().union(*(numbers_in(str(v)) for v in facts.values()))
    return numbers_in(text) <= allowed


def template(section: str, facts: dict) -> str:
    return TEMPLATES[section].format(**facts)


def _llm(section: str, facts: dict) -> str:
    import anthropic

    listing = "\n".join(f"- {k}: {v}" for k, v in facts.items())
    resp = anthropic.Anthropic().messages.create(model=MODEL, max_tokens=300, system=SYSTEM_PROMPT, messages=[{"role": "user", "content": f"Section: {section}\nFACTS:\n{listing}"}])
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def brief(section: str, facts: dict, writer=None) -> tuple[str, str]:
    if writer is None and os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("STORE_INSIGHTS_USE_LLM"):
        writer = _llm
    if writer is None:
        return template(section, facts), "template"
    try:
        text = writer(section, facts)
    except Exception:
        return template(section, facts), "template (language model unavailable)"
    if text and verified(text, facts):
        return text, "language model, numbers verified"
    return template(section, facts), "template (language model text rejected: number not in the calculation)"
