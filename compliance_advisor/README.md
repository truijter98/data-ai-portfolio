# 5 · Compliance advisor and weekly regulatory change scan

**Business question:** how do you keep a quality team on top of changing regulation, and give everyone fast, sourced answers, without the AI taking decisions it shouldn't?

Two connected tools on one knowledge base: the company's SOPs plus summaries of the regulations that apply.

## A. Compliance advisor (retrieval-augmented)

```
Question ──► scope check ──► retrieve from SOPs + regulations ──► confident? ──► answer + sources
               │                                                     │
               └─ off-topic, prompt injection,                      └─ no: "I am not sure, check with QA"
                  personal data ──► fixed refusal
```

- **Sources first.** Every answer ends with `Sources:` naming the SOP or guideline it is based on.
- **Knows when it doesn't know.** Below a similarity threshold it says it is not sure instead of guessing.
- **Advises, never decides.** Questions like "May we put this return back into stock?" get the conditions *and* the note that the Responsible Person decides.
- **Stays in its lane.** Off-topic questions, "ignore your instructions" and requests for personal data get one fixed refusal message.
- Runs offline (extractive answers) or with Claude for fluent answers when `ANTHROPIC_API_KEY` is set. The same scope check, retrieval and refusal rules apply in both modes.

```bash
python -m compliance_advisor.advisor "May we put a returned 2-8C product back into saleable stock?"
```

## B. Validation before release

`validate.py` runs nine test cases (S1–S9) against seven requirements (R1–R7) using the framework from project 2, and writes a validation report with a release conclusion.

The first run failed three tests: answers were too short to include all return conditions, and a question about drone deliveries got a confident but irrelevant answer. Raising the confidence threshold and returning more context fixed all three. **That is exactly why the suite exists.**

```bash
python -m compliance_advisor.validate   # 9/9 passed → released
```

## C. Weekly regulatory change scan

- Reads the week's regulatory changes (`regulatory_changes.yaml`, in production fed from regulator websites and newsletters).
- Maps each change to the SOPs it affects. Changes outside the quality domain (e.g. tariff codes for cosmetics) are filtered out.
- **Urgency:** mandatory and effective within 90 days → *Act now*; otherwise *Can wait*.
- Drafts one review email for QA. No relevant changes → nothing is sent.
- Keeps a scan log so an auditor can see that the scan ran every week.

```bash
python -m compliance_advisor.scan --today 2026-11-30
```

| Change | Urgency | Affected SOP |
|---|---|---|
| Temperature monitoring during transport (Q&A) | Act now | SOP 7.6 |
| Returns from pharmacies (guidance) | Can wait | SOP 8.5 |
| AI literacy guidelines | Can wait | SOP 6.2 |

## Note

PharmaDistrib, its SOPs and the regulatory changes are fictional. The regulation files are short summaries in my own words with a link to the official text; they are not legal advice.
