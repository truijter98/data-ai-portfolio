from __future__ import annotations

import numpy as np
import pandas as pd

from shared import pharmadistrib


def dirty_products(seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    df = pharmadistrib.load().products.copy()
    df.loc[3, "gtin"] = df.loc[3, "gtin"][:-1] + str((int(df.loc[3, "gtin"][-1]) + 1) % 10)
    df.loc[8, "gtin"] = df.loc[2, "gtin"]
    df.loc[11, "supplier_id"] = "S99"
    df.loc[14, "unit_cost_eur"] = 0
    df.loc[17, "storage"] = "fridge"
    df.loc[21, "pack_size"] = 15
    df.loc[24, "shelf_life_months"] = None
    df.loc[27, "sku"] = "PD1027"
    extra = df.iloc[[5]].copy()
    df = pd.concat([df, extra], ignore_index=True)
    return df.sample(frac=1, random_state=int(rng.integers(1e6))).reset_index(drop=True)


def returns(products: pd.DataFrame, n: int = 400, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    codes = rng.choice(["DAM", "EXP", "WRONG", "RECALL", "TEMP", "OTHER"], n, p=[0.3, 0.25, 0.2, 0.05, 0.1, 0.1])
    df = pd.DataFrame(
        {
            "return_id": [f"RET-{20000 + i}" for i in range(n)],
            "sku": rng.choice(products.sku.dropna().unique(), n),
            "reason_code": codes,
            "qty": rng.integers(1, 60, n),
            "batch": [f"B{rng.integers(10000, 99999)}" for _ in range(n)],
            "remark": np.where(rng.random(n) < 0.6, "see photo in ticket", ""),
        }
    )
    df.loc[rng.choice(n, 6, replace=False), "reason_code"] = "BROKEN"
    df.loc[rng.choice(n, 4, replace=False), "batch"] = None
    df.loc[rng.choice(n, 3, replace=False), "qty"] = 0
    df.loc[rng.choice(n, 2, replace=False), "sku"] = "PD-9999"
    return df
