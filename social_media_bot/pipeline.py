from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import yaml

HERE = Path(__file__).parent
STATE = HERE / "output"
MODEL = os.environ.get("SOCIAL_BOT_MODEL", "claude-haiku-5-5")
LIMITS = {"x": 4, "instagram": 2, "facebook": 2}
CAPTION_MAX = {"x": 280, "instagram": 2200, "facebook": 2000}


@dataclass
class Candidate:
    kind: str
    headline: str
    facts: dict
    score: float


@dataclass
class Post:
    id: str
    platform: str
    format: str
    caption: str
    facts: dict
    status: str = "awaiting_approval"
    problems: list[str] = field(default_factory=list)


def load_source(path: Path = HERE / "data" / "events.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def scan(src: dict, today: date) -> list[Candidate]:
    out = []
    for ev in src["history"]:
        d = date.fromisoformat(str(ev["date"]))
        if (d.month, d.day) == (today.month, today.day):
            years = today.year - d.year
            out.append(Candidate("on_this_day", ev["text"], {"years_ago": years, "year": d.year, **ev["numbers"]}, 0.6 + 0.1 * (ev["type"] == "record")))
    for m in src["milestones"]:
        gap = m["next"] - m["current"]
        if gap <= max(15, m["next"] * 0.01):
            out.append(Candidate("milestone", f"{m['player']} is {gap} {m['stat']} away from {m['next']}", {"gap": gap, "current": m["current"], "next": m["next"]}, 0.9 - gap / 1000))
    days = (date.fromisoformat(str(src["season_opener"])) - today).days
    if days in (100, 50, 30) or 0 < days <= 7:
        out.append(Candidate("countdown", f"{days} days until opening day", {"days": days}, 0.7))
    return sorted(out, key=lambda c: -c.score)


def _template(c: Candidate, platform: str) -> str:
    f = c.facts
    if c.kind == "on_this_day":
        text = f"On this day, {f['years_ago']} years ago ({f['year']}): {c.headline}."
    elif c.kind == "milestone":
        text = f"Milestone watch: {c.headline}. Currently at {f['current']}."
    else:
        text = f"{f['days']} days until opening day. Who are you watching this season?"
    tags = {"x": " #NBL", "instagram": "\n\n#baseball #NBL #onthisday", "facebook": ""}[platform]
    return text + tags


def write_captions(c: Candidate, platforms: list[str]) -> dict[str, str]:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return {p: _template(c, p) for p in platforms}
    import anthropic

    prompt = (
        "Write one social media caption per platform for a baseball history account. "
        "Use ONLY the numbers in FACTS; do not add any other number. Return JSON {platform: caption}.\n"
        f"HEADLINE: {c.headline}\nFACTS: {json.dumps(c.facts)}\nPLATFORMS: {platforms}\n"
        f"Max length: {json.dumps({p: CAPTION_MAX[p] for p in platforms})}"
    )
    resp = anthropic.Anthropic().messages.create(model=MODEL, max_tokens=800, messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in resp.content if b.type == "text")
    return json.loads(text[text.index("{") : text.rindex("}") + 1])


def check(post: Post, banned: list[str], published_hashes: set[str], counts: dict[str, int]) -> list[str]:
    problems = []
    allowed = {str(v) for v in post.facts.values()} | {str(LIMITS.get(post.platform, ""))}
    for n in re.findall(r"\d+(?:[.,]\d+)*", post.caption):
        if n.replace(",", "") not in allowed:
            problems.append(f"number {n} is not in the fact sheet")
    if any(b in post.caption.lower() for b in banned):
        problems.append("contains a banned term")
    if len(post.caption) > CAPTION_MAX[post.platform]:
        problems.append("caption too long")
    if _hash(post) in published_hashes:
        problems.append("duplicate of an earlier post")
    if counts.get(post.platform, 0) >= LIMITS[post.platform]:
        problems.append(f"daily limit for {post.platform} reached")
    return problems


def _hash(post: Post) -> str:
    return hashlib.sha1(f"{post.platform}|{post.caption.lower()}".encode()).hexdigest()[:12]


def _state(today: date) -> dict:
    f = STATE / "state.json"
    s = json.loads(f.read_text()) if f.exists() else {"published": [], "counts": {}}
    s["counts"] = s["counts"] if s.get("day") == today.isoformat() else {}
    s["day"] = today.isoformat()
    return s


def run(today: date, platforms: list[str], max_stories: int = 3) -> list[Post]:
    if (HERE / "KILL_SWITCH").exists():
        print("Kill switch active: nothing is prepared or published.")
        return []
    src = load_source()
    state = _state(today)
    posts = []
    for i, cand in enumerate(scan(src, today)[:max_stories]):
        for platform, caption in write_captions(cand, platforms).items():
            post = Post(f"{today:%Y%m%d}-{i}-{platform}", platform, "post", caption, cand.facts)
            post.problems = check(post, src["banned_terms"], set(state["published"]), state["counts"])
            post.status = "rejected" if post.problems else "awaiting_approval"
            posts.append(post)
    STATE.mkdir(exist_ok=True)
    (STATE / f"queue_{today.isoformat()}.json").write_text(json.dumps([asdict(p) for p in posts], indent=2), encoding="utf-8")
    (STATE / "state.json").write_text(json.dumps(state), encoding="utf-8")
    return posts


def approve_and_publish(posts: list[Post], today: date, decide, publisher) -> None:
    state = _state(today)
    for p in posts:
        if p.status != "awaiting_approval":
            continue
        if decide(p):
            publisher(p)
            p.status = "published"
            state["published"].append(_hash(p))
            state["counts"][p.platform] = state["counts"].get(p.platform, 0) + 1
        else:
            p.status = "discarded"
    (STATE / "state.json").write_text(json.dumps(state), encoding="utf-8")


def dry_run_publisher(post: Post) -> None:
    print(f"[dry-run] would publish to {post.platform}: {post.caption[:80]}")


def main(argv: list[str] | None = None) -> list[Post]:
    parser = argparse.ArgumentParser(description="Content pipeline with approval queue")
    parser.add_argument("--today", default=date.today().isoformat())
    parser.add_argument("--platforms", default="x,instagram,facebook")
    parser.add_argument("--approve-all", action="store_true", help="approve every post that passed the checks (demo)")
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.today)
    posts = run(today, args.platforms.split(","))
    for p in posts:
        print(f"\n[{p.status}] {p.platform}: {p.caption}" + (f"\n  problems: {p.problems}" if p.problems else ""))
    if args.approve_all:
        approve_and_publish(posts, today, lambda p: True, dry_run_publisher)
    return posts


if __name__ == "__main__":
    main()
