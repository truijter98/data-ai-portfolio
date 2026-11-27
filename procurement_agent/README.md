# 4 · AI procurement agent with human approval

**Business question:** can an AI agent take the routine work out of weekly purchasing, without ever ordering anything on its own?

## How it works

```
Buyer: "Prepare this week's orders"
   │
   ▼
LLM agent (Claude, tool use) ──► list_reorder_candidates   stock position vs. reorder point (project 1)
   │                         ──► stock_status              forecast, min/max, suggested quantity
   │                         ──► compare_quotes            price 50% · lead time 30% · on-time rate 20%
   │                         ──► draft_purchase_order      guardrails: valid quote, MOQ, max level
   │                         ──► draft_supplier_email      draft only, never sent
   ▼
Summary table ──► Human approval (buyer < EUR 5k ≤ manager) ──► audit log (JSONL)
```

## Guardrails (in code, not in the prompt)

| Risk | Control |
|---|---|
| Agent invents a price or stock figure | Every number comes from a tool; the prompt forbids guessing |
| Order to a supplier without a valid quote | Rejected by `draft_purchase_order` |
| Quantity not a multiple of the MOQ | Rejected |
| Far too much stock (position > 1.5 × max level) | Rejected, agent must correct or skip |
| Anything leaves the company unseen | Only drafts; approval required; above EUR 5,000 a manager must approve |
| No trace of what the agent did | Every tool call, draft, rejection and approval in `output/audit_log.jsonl` |

Prompts can be talked around; code cannot. That is why the critical rules live in the tools, and the prompt only explains how to work.

## Run

```bash
python -m procurement_agent.agent --offline            # rule-based, no API key needed
export ANTHROPIC_API_KEY=...                            # with Claude as the agent
python -m procurement_agent.agent --approve             # approve each draft interactively
python -m procurement_agent.agent --task "Only check the Cold & Flu category"
```

The model is set with `PROCUREMENT_AGENT_MODEL` (default `claude-sonnet-5-5`).

## Example (offline mode)

| SKU | Supplier | Qty | Value | Approval |
|---|---|---|---|---|
| PD-1011 | Valemont Care | 2000 | EUR 35,540 | manager |
| PD-1018 | Northlake Pharma | 2500 | EUR 35,525 | manager |
| PD-1025 | Valemont Care | 500 | EUR 5,890 | manager |

## Supplier scorecard

`scorecard.py` rates every supplier on 52 weeks of receipts: OTIF (50%), price index against the median quote (30%) and quality issues (20%). The agent's quote comparison uses the same on-time figures.

![Supplier scorecard](../docs/img/supplier_scorecard.png)

```bash
python -m procurement_agent.scorecard
```

## Governance

Registered as AI-002 in the AI register (project 2): limited risk, human approval required, GDP-relevant, so it is validated and changed only via change control.
