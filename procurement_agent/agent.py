from __future__ import annotations

import argparse
import json
import os

from procurement_agent.tools import TOOL_SCHEMAS, Workspace

MODEL = os.environ.get("PROCUREMENT_AGENT_MODEL", "claude-sonnet-5-5")
MAX_STEPS = 40

SYSTEM_PROMPT = """You are the purchasing assistant of PharmaDistrib, a pharmaceutical wholesaler.
Your job: find products that need replenishment, choose a supplier and quantity, and prepare purchase order drafts.

Rules:
- Use the tools for every number. Never guess stock, prices or lead times.
- Order the suggested quantity from stock_status unless you have a clear reason not to; state that reason.
- Prefer the highest-scoring quote. If you pick another supplier, explain why (e.g. a 2-8C product and a much shorter lead time).
- You only prepare drafts. Nothing is sent or confirmed without a human approving it.
- If a guardrail rejects a draft, fix the problem or skip the SKU and report it.
- Finish with a short summary table: SKU, supplier, qty, value, reason, approval needed from."""


def _call_tool(ws: Workspace, name: str, args: dict):
    return getattr(ws, name)(**args)


def run_llm(ws: Workspace, task: str) -> str:
    import anthropic

    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": task}]
    for _ in range(MAX_STEPS):
        resp = client.messages.create(model=MODEL, max_tokens=4096, system=SYSTEM_PROMPT, tools=TOOL_SCHEMAS, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text")
        results = []
        for block in resp.content:
            if block.type == "tool_use":
                try:
                    out = _call_tool(ws, block.name, block.input)
                except Exception as exc:
                    out = {"error": str(exc)}
                ws.log("tool_call", tool=block.name, input=block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(out, default=str)})
        messages.append({"role": "user", "content": results})
    return "Stopped: step limit reached."


def run_offline(ws: Workspace, limit: int = 5) -> str:
    rows = []
    for cand in ws.list_reorder_candidates()[:limit]:
        quotes = ws.compare_quotes(cand["sku"])
        best = quotes[0]
        reason = f"Best score {best['score']} (price EUR {best['unit_price_eur']}, {best['lead_time_days']} days lead time)"
        qty = max(cand["suggested_qty"], cand["moq_units"])
        po = ws.draft_purchase_order(cand["sku"], best["supplier_id"], qty, reason)
        if po["ok"]:
            ws.draft_supplier_email(po["po_id"])
            rows.append(f"| {cand['sku']} | {best['name']} | {qty} | EUR {po['value_eur']:,.2f} | {reason} | {po['approval_needed_from']} |")
        else:
            rows.append(f"| {cand['sku']} | — | — | — | Rejected: {'; '.join(po['problems'])} | — |")
    header = "| SKU | Supplier | Qty | Value | Reason | Approval |\n|---|---|---|---|---|---|"
    return "Offline mode (rule-based, no LLM):\n\n" + header + "\n" + "\n".join(rows)


def approval_loop(ws: Workspace, approver: str, auto: bool) -> None:
    for po in [o for o in ws.orders if o.status == "awaiting_approval"]:
        answer = "n" if auto else input(f"Approve {po.po_id}: {po.qty} x {po.sku} from {po.supplier_id}, EUR {po.value_eur:,.2f}? [y/N] ")
        if answer.strip().lower() == "y":
            ws.approve(po.po_id, approver)
        else:
            ws.log("po_left_pending", po_id=po.po_id)


def main(argv: list[str] | None = None) -> str:
    parser = argparse.ArgumentParser(description="Procurement agent for PharmaDistrib")
    parser.add_argument("--offline", action="store_true", help="run without an LLM")
    parser.add_argument("--approve", action="store_true", help="ask for approval of each draft")
    parser.add_argument("--task", default="Check which products need replenishment this week and prepare purchase order drafts for the five most urgent ones.")
    args = parser.parse_args(argv)

    ws = Workspace()
    use_llm = not args.offline and os.environ.get("ANTHROPIC_API_KEY")
    summary = run_llm(ws, args.task) if use_llm else run_offline(ws)
    print(summary)
    approval_loop(ws, approver=os.environ.get("USER", "buyer"), auto=not args.approve)
    print(f"\n{len(ws.orders)} drafts, {sum(o.status == 'approved' for o in ws.orders)} approved. Audit log: {ws.log_path}")
    return summary


if __name__ == "__main__":
    main()
