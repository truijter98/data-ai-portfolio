from __future__ import annotations

import numpy as np
import pandas as pd

from shared import pharmadistrib


def receipts(ds: pharmadistrib.Dataset, weeks: int = 52, seed: int = 5) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for s in ds.suppliers.itertuples():
        skus = ds.products[ds.products.supplier_id == s.supplier_id].sku.tolist() or ds.products.sku.tolist()[:3]
        for w in range(weeks):
            for sku in rng.choice(skus, size=min(len(skus), 2), replace=False):
                promised = s.lead_time_days
                late = rng.random() > s.on_time_rate
                actual = promised + (int(rng.integers(1, 8)) if late else int(rng.integers(-1, 1)))
                ordered = int(rng.choice([200, 500, 1000]))
                fill = 1.0 if rng.random() < s.on_time_rate + 0.02 else float(rng.uniform(0.7, 0.98))
                rows.append(
                    {
                        "supplier_id": s.supplier_id,
                        "week": w + 1,
                        "sku": sku,
                        "promised_days": promised,
                        "actual_days": actual,
                        "ordered": ordered,
                        "received": int(ordered * fill),
                        "quality_issue": rng.random() < (1 - s.on_time_rate) / 4,
                    }
                )
    return pd.DataFrame(rows)


def scorecard(ds: pharmadistrib.Dataset) -> pd.DataFrame:
    r = receipts(ds)
    r["on_time"] = r.actual_days <= r.promised_days
    r["in_full"] = r.received >= r.ordered
    r["otif"] = r.on_time & r.in_full
    price_index = ds.quotes.assign(rel=ds.quotes.unit_price_eur / ds.quotes.groupby("sku").unit_price_eur.transform("median")).groupby("supplier_id").rel.mean()
    card = r.groupby("supplier_id").agg(
        deliveries=("sku", "size"),
        otif=("otif", "mean"),
        on_time=("on_time", "mean"),
        in_full=("in_full", "mean"),
        avg_delay_days=("actual_days", lambda s: float((s - r.loc[s.index, "promised_days"]).clip(lower=0).mean())),
        quality_issues=("quality_issue", "sum"),
    )
    card["price_index"] = price_index.reindex(card.index).round(3)
    card = card.join(ds.suppliers.set_index("supplier_id")[["name", "country"]])
    card["score"] = (0.5 * card.otif + 0.3 * (2 - card.price_index).clip(0, 1) + 0.2 * (1 - card.quality_issues / card.deliveries)).round(3)
    card["rating"] = pd.cut(card.score, [0, 0.9, 0.95, 1.01], labels=["Improve", "Watch", "Preferred"]).astype(str)
    return card.sort_values("score", ascending=False).round(3)


if __name__ == "__main__":
    print(scorecard(pharmadistrib.load()).to_markdown())
