# 2 · AI governance: register, EU AI Act classification and validation

**Business question:** how does a GDP-regulated company use AI responsibly without slowing everything down?

## What it does

| Part | File | What you get |
|---|---|---|
| Framework | `docs/framework.md` | Principles, roles, lifecycle gates, AI Act mapping, cost governance |
| AI register | `registry/ai_systems.yaml` | Six example systems, from forecasting to a (rejected) emotion-detection proposal |
| Classifier | `classifier.py` | Risk class per system (prohibited / high / limited / minimal) with the reason, the AI Act obligations and the internal controls as a checklist |
| Validation | `validation.py` | Requirements R1–R7, test cases, automatic evaluation and a validation report with a release conclusion. Used by the compliance advisor in project 5. |

## Example output

| ID | System | Risk | Why |
|---|---|---|---|
| AI-001 | Demand forecasting model | minimal | No prohibited, high-risk or transparency trigger |
| AI-002 | Procurement agent | limited | Interacts with people or generates content |
| AI-005 | CV screening tool (proposed) | **high** | Recruitment and selection (Annex III, point 4) |
| AI-006 | Emotion detection on warehouse cameras | **prohibited** | Emotion recognition in the workplace (Art. 5(1)(f)) |

## Design choices

- **Rules, not an LLM, for classification.** The outcome must be explainable and repeatable during an audit.
- **The register is plain YAML.** Readable by the business, versioned in git, easy to review in a pull request.
- **Validation follows computerised-system practice.** Each requirement is traced to tests; the report states whether the system may be released.

## Run

```bash
python -m ai_governance.classifier
```

The classification is not legal advice; it is a first-line triage that tells you when to involve legal and the DPO.
