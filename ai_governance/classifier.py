from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import yaml

REGISTRY = Path(__file__).parent / "registry" / "ai_systems.yaml"


class Risk(str, Enum):
    PROHIBITED = "prohibited"
    HIGH = "high"
    LIMITED = "limited"
    MINIMAL = "minimal"


PROHIBITED_AREAS = {
    "workplace_emotion_recognition": "Emotion recognition in the workplace (Art. 5(1)(f))",
    "social_scoring": "Social scoring (Art. 5(1)(c))",
    "untargeted_face_scraping": "Untargeted scraping of facial images (Art. 5(1)(e))",
    "manipulative_techniques": "Subliminal or manipulative techniques (Art. 5(1)(a))",
}

HIGH_RISK_AREAS = {
    "employment": "Recruitment, selection or worker management (Annex III, point 4)",
    "biometrics": "Remote biometric identification (Annex III, point 1)",
    "critical_infrastructure": "Safety component of critical infrastructure (Annex III, point 2)",
    "education": "Access to or assessment in education (Annex III, point 3)",
    "essential_services": "Access to essential private or public services, e.g. credit scoring (Annex III, point 5)",
    "medical_device_safety_component": "Safety component of a product under EU harmonisation law, e.g. MDR (Art. 6(1))",
}

OBLIGATIONS = {
    Risk.PROHIBITED: ["Stop: may not be placed on the market or used in the EU."],
    Risk.HIGH: [
        "Risk management system across the lifecycle (Art. 9)",
        "Data governance for training, validation and test data (Art. 10)",
        "Technical documentation and record-keeping / logging (Art. 11-12)",
        "Instructions for use and transparency to deployers (Art. 13)",
        "Effective human oversight by trained staff (Art. 14)",
        "Accuracy, robustness and cybersecurity (Art. 15)",
        "As deployer: fundamental rights impact assessment where required, inform workers' representatives (Art. 26-27)",
    ],
    Risk.LIMITED: [
        "Tell users they are interacting with an AI system (Art. 50(1))",
        "Mark AI-generated content where applicable (Art. 50(2))",
    ],
    Risk.MINIMAL: ["No specific AI Act obligations; apply the internal AI policy."],
}

INTERNAL_CONTROLS = {
    "always": [
        "Registered in the AI register with a named owner",
        "AI literacy: users trained on limits of the system (Art. 4)",
    ],
    "gdp_relevant": [
        "Validated before use; validation evidence kept (EU GDP 2013/C 343/01, 3.5 / Annex 11 principles)",
        "Changes to prompts, sources, model or flows only via change control",
        "Fixed regression test set re-run after every change",
    ],
    "general_purpose_llm": [
        "Answers must cite a verifiable source; no source means 'not sure'",
        "Scope restriction and refusal message for off-topic questions",
        "Monthly cost budget with alerts; usage reviewed in the quality meeting",
    ],
    "human_approval_required": ["No action leaves the company without explicit human approval (audit log of approvals)"],
    "uses_personal_data": ["DPIA under GDPR Art. 35 before go-live; data minimisation"],
}


@dataclass
class Assessment:
    id: str
    name: str
    risk: Risk
    reasons: list[str] = field(default_factory=list)
    obligations: list[str] = field(default_factory=list)
    controls: list[str] = field(default_factory=list)


def classify(system: dict) -> Assessment:
    areas = set(system.get("use_areas", []))
    reasons: list[str] = []
    if hits := areas & PROHIBITED_AREAS.keys():
        risk = Risk.PROHIBITED
        reasons = [PROHIBITED_AREAS[a] for a in sorted(hits)]
    elif hits := areas & HIGH_RISK_AREAS.keys():
        risk = Risk.HIGH
        reasons = [HIGH_RISK_AREAS[a] for a in sorted(hits)]
    elif system.get("interacts_with_people") or system.get("generates_content"):
        risk = Risk.LIMITED
        reasons = ["Interacts with people or generates content (transparency obligations)"]
    else:
        risk = Risk.MINIMAL
        reasons = ["No prohibited, high-risk or transparency trigger"]

    controls = list(INTERNAL_CONTROLS["always"])
    for flag in ("gdp_relevant", "uses_personal_data"):
        if system.get(flag):
            controls += INTERNAL_CONTROLS[flag]
    if system.get("vendor_model") == "general_purpose_llm":
        controls += INTERNAL_CONTROLS["general_purpose_llm"]
    if system.get("autonomy") == "human_approval_required":
        controls += INTERNAL_CONTROLS["human_approval_required"]

    return Assessment(system["id"], system["name"], risk, reasons, list(OBLIGATIONS[risk]), controls)


def load_registry(path: Path = REGISTRY) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def report(assessments: list[Assessment]) -> str:
    lines = ["# AI register — risk classification (PharmaDistrib, fictional)", "", "| ID | System | Risk | Why |", "|---|---|---|---|"]
    lines += [f"| {a.id} | {a.name} | **{a.risk.value}** | {'; '.join(a.reasons)} |" for a in assessments]
    for a in assessments:
        lines += ["", f"## {a.id} · {a.name} — {a.risk.value}", "", "**AI Act obligations**", ""]
        lines += [f"- [ ] {o}" for o in a.obligations]
        lines += ["", "**Internal controls**", ""]
        lines += [f"- [ ] {c}" for c in a.controls]
    return "\n".join(lines) + "\n"


def main() -> list[Assessment]:
    assessments = [classify(s) for s in load_registry()]
    out = Path(__file__).parent / "output"
    out.mkdir(exist_ok=True)
    text = report(assessments)
    (out / "ai_register_assessment.md").write_text(text, encoding="utf-8")
    print(text)
    return assessments


if __name__ == "__main__":
    main()
