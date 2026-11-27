from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from ops_kpi_pipeline.sample_exports import make_exports

BASE = Path(__file__).parent / "workdir"
SOURCES = {
    "outbound": "Outbound lines W{week:02d}.xlsx",
    "inbound": "Inbound performance W{week:02d}.xlsx",
    "not_delivered": "Not delivered W{week:02d}.csv",
}
TARGETS = {"on_time_rate": 0.95, "not_delivered_rate": 0.002, "scans_per_hour": 22.0}


@dataclass
class Paths:
    base: Path

    @property
    def inbox(self) -> Path:
        return self.base / "inbox"

    @property
    def archive(self) -> Path:
        return self.base / "archive"

    @property
    def status(self) -> Path:
        return self.base / "status"

    @property
    def logs(self) -> Path:
        return self.base / "logs"

    @property
    def kpi_file(self) -> Path:
        return self.base / "output" / "Weekly KPIs.xlsx"


class PipelineError(RuntimeError):
    pass


def _find(paths: Paths, key: str, week: int) -> Path:
    f = paths.inbox / SOURCES[key].format(week=week)
    if not f.exists():
        raise PipelineError(f"Missing source file: {f.name}")
    return f


def _read_inbound(f: Path) -> pd.DataFrame:
    raw = pd.read_excel(f, header=None)
    header_row = raw.index[raw.iloc[:, 0].astype(str).str.strip().str.lower() == "team"][0]
    df = pd.read_excel(f, skiprows=header_row)
    missing = {"team", "scans", "hours"} - set(df.columns)
    if missing:
        raise PipelineError(f"{f.name}: columns missing: {sorted(missing)}")
    return df


def compute_kpis(paths: Paths, year: int, week: int) -> dict:
    out = pd.read_excel(_find(paths, "outbound", week))
    inbound = _read_inbound(_find(paths, "inbound", week))
    nd = pd.read_csv(_find(paths, "not_delivered", week), sep=";", decimal=",")
    if len(out) < 5:
        raise PipelineError(f"Outbound export has {len(out)} days, expected 5")

    lines = int(out.order_lines.sum())
    per_team = inbound.groupby("team").agg(scans=("scans", "sum"), hours=("hours", "sum"))
    per_team["scans_per_hour"] = (per_team.scans / per_team.hours).round(1)
    row = {
        "year": year,
        "week": f"W{week:02d}",
        "order_lines": lines,
        "on_time_rate": round(out.lines_on_time.sum() / lines, 4),
        "not_delivered_rate": round(nd.lines_not_delivered.sum() / lines, 5),
        "scans_per_hour": round(per_team.scans.sum() / per_team.hours.sum(), 1),
    }
    row |= {f"sph_{t.lower().replace('-', '_')}": v for t, v in per_team.scans_per_hour.items()}
    return row


def write_kpis(paths: Paths, row: dict) -> pd.DataFrame:
    paths.kpi_file.parent.mkdir(parents=True, exist_ok=True)
    existing = pd.read_excel(paths.kpi_file) if paths.kpi_file.exists() else pd.DataFrame()
    if not existing.empty:
        existing = existing[~((existing.year == row["year"]) & (existing.week == row["week"]))]
    table = pd.concat([existing, pd.DataFrame([row])], ignore_index=True).sort_values(["year", "week"])
    table.to_excel(paths.kpi_file, index=False)
    return table


def flags(row: dict) -> list[str]:
    out = []
    if row["on_time_rate"] < TARGETS["on_time_rate"]:
        out.append(f"On-time rate {row['on_time_rate']:.1%} below target {TARGETS['on_time_rate']:.0%}")
    if row["not_delivered_rate"] > TARGETS["not_delivered_rate"]:
        out.append(f"Not-delivered rate {row['not_delivered_rate']:.2%} above target {TARGETS['not_delivered_rate']:.2%}")
    if row["scans_per_hour"] < TARGETS["scans_per_hour"]:
        out.append(f"Scans per hour {row['scans_per_hour']} below target {TARGETS['scans_per_hour']}")
    return out


def run(year: int, week: int, base: Path = BASE, dry_run: bool = False, force: bool = False) -> dict:
    paths = Paths(base)
    for d in (paths.inbox, paths.archive, paths.status, paths.logs):
        d.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger(f"kpi.{year}.{week}")
    log.handlers.clear()
    log.addHandler(logging.FileHandler(paths.logs / f"{date.today().isoformat()}.log", encoding="utf-8"))
    log.setLevel(logging.INFO)

    status_file = paths.status / f"{year}-W{week:02d}.json"
    if status_file.exists() and not force and json.loads(status_file.read_text())["status"] == "done":
        log.info("Week %s-%s already processed, skipped", year, week)
        return {"status": "skipped", "reason": "already processed"}

    try:
        row = compute_kpis(paths, year, week)
    except PipelineError as exc:
        log.error(str(exc))
        status_file.write_text(json.dumps({"status": "error", "error": str(exc), "at": datetime.now().isoformat(timespec="seconds")}))
        return {"status": "error", "error": str(exc)}

    result = {"status": "dry-run" if dry_run else "done", "kpis": row, "flags": flags(row)}
    if not dry_run:
        write_kpis(paths, row)
        target = paths.archive / f"{year}-W{week:02d}"
        target.mkdir(exist_ok=True)
        for key in SOURCES:
            shutil.move(str(_find(paths, key, week)), target)
        status_file.write_text(json.dumps({"status": "done", "at": datetime.now().isoformat(timespec="seconds"), "flags": result["flags"]}))
    log.info("Week %s-W%02d: %s", year, week, json.dumps(result))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Weekly warehouse KPI consolidation")
    parser.add_argument("--year", type=int, default=date.today().isocalendar().year)
    parser.add_argument("--week", type=int, default=date.today().isocalendar().week - 1)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--demo", action="store_true", help="generate sample exports first")
    args = parser.parse_args(argv)

    if args.demo:
        make_exports(Paths(BASE).inbox, args.year, args.week)
    result = run(args.year, args.week, dry_run=args.dry_run, force=args.force)
    print(json.dumps(result, indent=2, default=str))
    return {"done": 0, "dry-run": 0, "skipped": 0}.get(result["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
