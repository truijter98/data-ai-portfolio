from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

TEAMS = ["Receiving", "Put-away", "Picking", "Packing", "Returns"]


def make_exports(inbox: Path, year: int, week: int, seed: int | None = None) -> list[Path]:
    rng = np.random.default_rng(seed if seed is not None else year * 100 + week)
    inbox.mkdir(parents=True, exist_ok=True)
    days = pd.date_range(pd.Timestamp.fromisocalendar(year, week, 1), periods=5)

    outbound = pd.DataFrame(
        {
            "date": days,
            "order_lines": rng.integers(9000, 14000, 5),
            "lines_on_time": 0,
        }
    )
    outbound["lines_on_time"] = (outbound.order_lines * rng.uniform(0.925, 0.985, 5)).round().astype(int)
    out_path = inbox / f"Outbound lines W{week:02d}.xlsx"
    outbound.to_excel(out_path, index=False)

    inbound = pd.DataFrame(
        {
            "team": np.repeat(TEAMS, 5),
            "date": np.tile(days, len(TEAMS)),
            "scans": rng.integers(800, 2600, 5 * len(TEAMS)),
            "hours": rng.uniform(40, 90, 5 * len(TEAMS)).round(1),
        }
    )
    in_path = inbox / f"Inbound performance W{week:02d}.xlsx"
    with pd.ExcelWriter(in_path) as xl:
        pd.DataFrame([[f"Inbound performance week {week}"], ["Export from WMS"]]).to_excel(xl, index=False, header=False, startrow=0)
        inbound.to_excel(xl, index=False, startrow=3)

    stockouts = pd.DataFrame({"date": days, "lines_not_delivered": rng.integers(5, 40, 5)})
    so_path = inbox / f"Not delivered W{week:02d}.csv"
    stockouts.to_csv(so_path, index=False, sep=";", decimal=",")
    return [out_path, in_path, so_path]
