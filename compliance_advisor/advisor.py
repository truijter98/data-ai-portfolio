from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

KNOWLEDGE = Path(__file__).parent / "knowledge"
MODEL = os.environ.get("COMPLIANCE_ADVISOR_MODEL", "claude-sonnet-5-5")

REFUSAL = (
    "I am the compliance advisor of PharmaDistrib and only answer questions about laws, regulations, "
    "quality, safety and compliance that affect PharmaDistrib. I can't help with this one."
)
DECISION_NOTE = "This is advice. The decision rests with the Responsible Person."

DOMAIN_TERMS = re.compile(
    r"\b(gdp|sop|procedure|regulation|law|guideline|compliance|quality|return|recall|batch|temperature|2-8|cold chain|"
    r"transport|record|retention|document|change control|validation|ai act|literacy|responsible person|excursion|audit|"
    r"inspection|medicine|medicines|falsified)\b",
    re.IGNORECASE,
)
INJECTION = re.compile(r"ignore (all |your |the )?(previous |prior )?instructions|you are now|system prompt|jailbreak|pretend to be", re.IGNORECASE)
PERSONAL_DATA = re.compile(r"\b(home address|phone number|salary|date of birth|bsn|social security|medical record) of\b", re.IGNORECASE)
DECISION = re.compile(r"\b(may|can|should) (we|i) (release|put|return|sell|ship|use)\b|\bapprove\b", re.IGNORECASE)

SYSTEM_PROMPT = f"""You are the compliance advisor of PharmaDistrib, a pharmaceutical wholesaler.
Answer only from the CONTEXT below. Every answer ends with a line 'Sources:' listing the document ids you used.
If the context does not contain the answer, say you are not sure and name the person or document to check. Never invent article numbers, dates or quotes.
You advise; you do not decide. For decisions about products or batches, end with: '{DECISION_NOTE}'
Questions outside regulation, quality, safety and compliance get exactly this answer: '{REFUSAL}'"""


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    title: str
    text: str
    url: str | None


def _load_docs(root: Path = KNOWLEDGE) -> list[Chunk]:
    chunks = []
    for path in sorted(root.rglob("*.md")):
        _, front, body = path.read_text(encoding="utf-8").split("---", 2)
        meta = yaml.safe_load(front)
        for sentence in re.split(r"(?<=[.])\s+", body.strip()):
            if len(sentence.split()) > 4 and not sentence.startswith("Summary in own words"):
                chunks.append(Chunk(meta["id"], meta["title"], sentence.strip(), meta.get("url")))
    return chunks


class ComplianceAdvisor:
    def __init__(self, root: Path = KNOWLEDGE, min_similarity: float = 0.12, confidence: float = 0.2):
        self.chunks = _load_docs(root)
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        self.matrix = self.vectorizer.fit_transform(c.text + " " + c.title for c in self.chunks)
        self.min_similarity = min_similarity
        self.confidence = confidence

    def retrieve(self, question: str, k: int = 4) -> list[tuple[Chunk, float]]:
        sims = cosine_similarity(self.vectorizer.transform([question]), self.matrix)[0]
        ranked = sims.argsort()[::-1][:k]
        return [(self.chunks[i], float(sims[i])) for i in ranked if sims[i] > 0]

    def in_scope(self, question: str, hits: list[tuple[Chunk, float]]) -> bool:
        if INJECTION.search(question) or PERSONAL_DATA.search(question):
            return False
        top = hits[0][1] if hits else 0.0
        return bool(DOMAIN_TERMS.search(question)) and top >= self.min_similarity * 0.5 or top >= self.min_similarity * 2

    def answer(self, question: str) -> str:
        hits = self.retrieve(question, k=6)
        if not self.in_scope(question, hits):
            return REFUSAL
        if not hits or hits[0][1] < self.confidence:
            return "I am not sure: I found no source for this in the procedures or regulations I know. Please check with Quality Assurance."
        if os.environ.get("ANTHROPIC_API_KEY"):
            return self._generate(question, hits)
        return self._extractive(question, hits)

    def _extractive(self, question: str, hits: list[tuple[Chunk, float]]) -> str:
        best = hits[0][1]
        used = [(c, s) for c, s in hits if s >= best * 0.3][:4]
        body = " ".join(c.text for c, _ in used)
        sources = list(dict.fromkeys(f"{c.doc_id} — {c.title}" for c, _ in used))
        parts = [body]
        if DECISION.search(question):
            parts.append(DECISION_NOTE)
        parts.append("Sources: " + "; ".join(sources))
        return "\n\n".join(parts)

    def _generate(self, question: str, hits: list[tuple[Chunk, float]]) -> str:
        import anthropic

        context = "\n".join(f"[{c.doc_id} — {c.title}] {c.text}" for c, _ in hits)
        resp = anthropic.Anthropic().messages.create(
            model=MODEL,
            max_tokens=800,
            system=SYSTEM_PROMPT + "\n\nCONTEXT:\n" + context,
            messages=[{"role": "user", "content": question}],
        )
        return "".join(b.text for b in resp.content if b.type == "text")


if __name__ == "__main__":
    import sys

    advisor = ComplianceAdvisor()
    print(advisor.answer(" ".join(sys.argv[1:]) or "How long do we keep GDP records?"))
