from __future__ import annotations

from pathlib import Path

import yaml

HERE = Path(__file__).parent
MODEL = HERE / "cube" / "model"


def load() -> tuple[dict, list]:
    cubes = {}
    for path in sorted((MODEL / "cubes").glob("*.yml")):
        for cube in yaml.safe_load(path.read_text(encoding="utf-8"))["cubes"]:
            cubes[cube["name"]] = cube
    views = []
    for path in sorted((MODEL / "views").glob("*.yml")):
        views += yaml.safe_load(path.read_text(encoding="utf-8"))["views"]
    return cubes, views


def members(view: dict, cubes: dict, kind: str) -> list[dict]:
    out = []
    for part in view["cubes"]:
        cube = cubes[part["join_path"].split(".")[-1]]
        names = [m["name"] for m in cube.get(kind, []) if m.get("public", True)]
        chosen = names if part.get("includes") == "*" else [n for n in names if n in part.get("includes", [])]
        out += [m for m in cube.get(kind, []) if m["name"] in chosen and m["name"] not in part.get("excludes", [])]
    return out


def policy_text(view: dict) -> list[str]:
    lines = []
    for policy in view.get("access_policy", []):
        groups = policy.get("groups") or [policy["group"]]
        level = policy.get("member_level", {})
        scope = "everything" if level.get("includes") == "*" else f"everything except {', '.join(level.get('excludes', []))}"
        rows = policy.get("row_level", {}).get("filters", [])
        row = "" if not rows else "; only rows where " + " and ".join(f"{f['member']} {f['operator']} the user's own {f['member']}" for f in rows)
        lines.append(f"- **{', '.join(groups)}**: {scope}{row}")
    return lines + ["- Everyone else: no access"]


def main() -> Path:
    cubes, views = load()
    lines = [
        "# Metric dictionary",
        "",
        "Generated from the Cube data model (`python -m metrics_layer.build_dictionary`). Do not edit by hand: change the definition in `cube/model/`, and this page and every dashboard change with it.",
    ]
    for view in views:
        lines += ["", f"## {view['name']}", "", view.get("description", ""), "", "| Metric | Definition | Owner |", "|---|---|---|"]
        for m in members(view, cubes, "measures"):
            definition = " ".join(m.get("description", "").split()) or "–"
            lines.append(f"| `{view['name']}.{m['name']}` | {definition} | {m.get('meta', {}).get('owner', '–')} |")
        dims = ", ".join(f"`{d['name']}`" for d in members(view, cubes, "dimensions"))
        lines += ["", f"Can be split by: {dims}.", "", "Who can see it:", ""] + policy_text(view)
    path = HERE / "docs" / "metric_dictionary.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(main())
