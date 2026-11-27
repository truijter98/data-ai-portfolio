# AI governance framework — PharmaDistrib (fictional)

A practical framework for a mid-sized, GDP-regulated wholesaler. It is meant to be used, not filed.

## 1. Principles

1. **Every AI system has an owner.** No owner, no production use.
2. **AI advises, people decide.** Quality decisions, product release and anything that leaves the company stay with a named person.
3. **No source, no answer.** Generative systems must cite where an answer comes from, and say when they are unsure.
4. **Validated before use, re-validated after change.** Same discipline as any other computerised system in a GDP environment.
5. **Costs are visible.** Every system that consumes paid AI capacity has a monthly budget with alerts.

## 2. Roles

| Role | Responsibility |
|---|---|
| AI owner (business) | Purpose, users, acceptance of residual risk |
| System administrator | Configuration, sources, prompts, flows, cost monitoring |
| Quality Assurance | Validation, change control, periodic review |
| Responsible Person (GDP) | Final say on anything that affects product quality or release |
| Data Protection Officer | DPIA and GDPR questions when personal data is involved |
| AI governance lead | Register, classification, policy, AI literacy training |

## 3. Lifecycle

```
Intake ──► Classify ──► Design controls ──► Validate ──► Release ──► Monitor ──► Change / Retire
             │                                  ▲                      │
             └── prohibited? stop               └──── change control ◄─┘
```

| Stage | Gate | Evidence |
|---|---|---|
| Intake | Business case and owner | Entry in `registry/ai_systems.yaml` |
| Classify | EU AI Act risk class and internal controls | `python -m ai_governance.classifier` output |
| Validate | Requirements (R1–R7) each covered by at least one test; all tests pass | `validation.py` report |
| Release | Owner and QA sign off | Signed validation report |
| Monitor | Monthly: cost vs. budget, incidents, user feedback. Quarterly: regression test set re-run | Quality meeting minutes |
| Change | Any change to model, prompt, sources, flows or recipients | Change control record + re-run of test set |

## 4. EU AI Act in practice

| Class | Examples here | What we do |
|---|---|---|
| Prohibited | Emotion recognition on warehouse cameras | Rejected at intake |
| High risk | CV screening for vacancies | Only via a vendor that provides AI Act conformity; DPIA; human review of every ranking; inform works council |
| Limited | Compliance advisor, procurement agent, regulatory scan | Users know it is AI; output marked as AI-generated draft |
| Minimal | Demand forecasting | Internal policy only |

Applies to all: AI literacy for users (Art. 4). Check the current application dates of the high-risk obligations before planning; they have been subject to change.

## 5. Generative AI controls

- Scope restriction with a fixed refusal message, tested with attempts to bypass the instructions.
- Retrieval from controlled sources first (own SOPs, regulator websites), open internet last.
- Answers cite the source; the user is instructed to check it before acting.
- No personal data in prompts or knowledge sources unless a DPIA allows it.
- A fixed regression test set, re-run after every change and every model update by the vendor.

## 6. Cost governance

| Item | Control |
|---|---|
| Budget | Monthly budget per system, alert at 80% and 100% |
| Unit cost | Known cost per run (e.g. one regulatory scan) and per question |
| Review | Consumption discussed monthly; unexpected spikes investigated |
