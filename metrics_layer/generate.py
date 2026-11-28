from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
DB = HERE / "warehouse.duckdb"
START, END = pd.Timestamp("2024-01-01"), pd.Timestamp("2026-11-30")
N_LEADS = 1600
STORAGE_VERSION = "v1.4.0"
SEGMENTS = {
    "SMB": {"share": 0.60, "arr": 6_000, "churn": 0.022, "cycle": 20, "win": 1.10},
    "Mid-market": {"share": 0.30, "arr": 24_000, "churn": 0.012, "cycle": 45, "win": 1.00},
    "Enterprise": {"share": 0.10, "arr": 90_000, "churn": 0.006, "cycle": 90, "win": 0.80},
}
CHANNELS = {
    "Paid search": {"share": 0.28, "win": 0.16, "raw": ["Paid search", "paid_search", "PAID SEARCH", "Google Ads"]},
    "Content": {"share": 0.22, "win": 0.24, "raw": ["Content", "content / seo", "Blog", "SEO"]},
    "Events": {"share": 0.14, "win": 0.30, "raw": ["Events", "event", "Conference"]},
    "Outbound": {"share": 0.20, "win": 0.20, "raw": ["Outbound", "outbound sdr", "Cold email"]},
    "Referral": {"share": 0.08, "win": 0.40, "raw": ["Referral", "referral ", "Customer referral"]},
    "Webinar": {"share": 0.08, "win": 0.24, "raw": ["Webinar", "webinar", "Online event"]},
}
COUNTRIES = {"BE": "EUR", "NL": "EUR", "DE": "EUR", "FR": "EUR", "GB": "GBP", "US": "USD"}
PLAN_FX = {"EUR": 1.00, "GBP": 1.17, "USD": 0.92}
INDUSTRIES = ["Consumer goods", "Retail", "Financial services", "Technology", "Media", "Healthcare"]


def month_starts() -> pd.DatetimeIndex:
    return pd.date_range(START, END, freq="MS")


def build(seed: int = 11) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    months = month_starts()
    weights = np.linspace(1.0, 3.0, len(months))
    seg_names, ch_names, countries = list(SEGMENTS), list(CHANNELS), list(COUNTRIES)
    accounts, touches, opps, subs, invoices, usage = [], [], [], [], [], []
    opp_id = sub_id = touch_id = inv_id = 0

    for i in range(N_LEADS):
        account_id = f"ACC-{10000 + i}"
        segment = rng.choice(seg_names, p=[SEGMENTS[s]["share"] for s in seg_names])
        country = rng.choice(countries, p=[0.22, 0.12, 0.12, 0.10, 0.24, 0.20])
        currency = COUNTRIES[country]
        created = rng.choice(months, p=weights / weights.sum()) + pd.Timedelta(days=int(rng.integers(0, 27)))
        accounts.append({"id": account_id, "account_name": f"Company {10000 + i}", "segment": segment, "billing_country": country, "industry": rng.choice(INDUSTRIES), "created_at": created})

        first = rng.choice(ch_names, p=[CHANNELS[c]["share"] for c in ch_names])
        ts = created
        for k in range(int(rng.integers(1, 6))):
            channel = first if k == 0 else rng.choice(ch_names)
            touch_id += 1
            touches.append({"touch_id": touch_id, "account_id": account_id, "touched_at": ts, "channel_raw": rng.choice(CHANNELS[channel]["raw"])})
            ts = ts + pd.Timedelta(days=int(rng.integers(1, 15)))

        if rng.random() > (0.65 if segment == "Enterprise" else 0.55):
            continue
        seg = SEGMENTS[segment]
        opp_created = ts + pd.Timedelta(days=int(rng.integers(1, 10)))
        if opp_created > END:
            continue
        closed = opp_created + pd.Timedelta(days=int(max(3, rng.lognormal(np.log(seg["cycle"]), 0.45))))
        amount = float(np.round(rng.lognormal(np.log(seg["arr"]), 0.4) / PLAN_FX[currency], -2))
        won = rng.random() < CHANNELS[first]["win"] * seg["win"]
        stage = "open" if closed > END else ("won" if won else "lost")
        opp_id += 1
        opps.append({"opportunity_id": f"OPP-{opp_id}", "account_id": account_id, "type": "new", "created_at": opp_created, "closed_at": None if stage == "open" else closed, "stage": stage, "amount": amount, "currency": currency, "_loaded_at": closed if stage != "open" else END})
        if stage != "won":
            continue

        engagement = float(rng.beta(4, 2))
        mrr = round(amount / 12, 2)
        period_start = (closed + pd.offsets.MonthBegin(1)).normalize()
        active_months = [m for m in months if m >= period_start]
        current_start = period_start
        for n, m in enumerate(active_months):
            month_end = m + pd.offsets.MonthEnd(0)
            inv_id += 1
            invoices.append({"invoice_id": f"INV-{inv_id}", "account_id": account_id, "invoice_date": m, "amount": mrr, "currency": currency, "status": "open" if (m == months[-1] and rng.random() < 0.4) or rng.random() < 0.01 else "paid"})
            usage.append({"account_id": account_id, "month": m, "interviews_completed": int(rng.poisson(max(1.0, mrr * PLAN_FX[currency] / 40 * engagement))), "active_seats": int(max(1, rng.poisson(2 + mrr * PLAN_FX[currency] / 400 * engagement)))})
            if m == months[-1]:
                break
            if n >= 2 and rng.random() < seg["churn"] * (1.9 - 1.5 * engagement):
                sub_id += 1
                subs.append({"subscription_id": f"SUB-{sub_id}", "account_id": account_id, "started_on": current_start, "ended_on": month_end, "mrr": mrr, "currency": currency})
                current_start = None
                break
            change = rng.random()
            if change < 0.03 * (0.5 + engagement) or (0.97 < change < 0.978):
                factor = rng.uniform(1.15, 1.6) if change < 0.5 else rng.uniform(0.6, 0.9)
                new_mrr = round(mrr * factor, 2)
                sub_id += 1
                subs.append({"subscription_id": f"SUB-{sub_id}", "account_id": account_id, "started_on": current_start, "ended_on": month_end, "mrr": mrr, "currency": currency})
                if new_mrr > mrr:
                    opp_id += 1
                    opps.append({"opportunity_id": f"OPP-{opp_id}", "account_id": account_id, "type": "expansion", "created_at": m, "closed_at": month_end, "stage": "won", "amount": round((new_mrr - mrr) * 12, 2), "currency": currency, "_loaded_at": month_end})
                mrr, current_start = new_mrr, m + pd.offsets.MonthBegin(1)
        if current_start is not None:
            sub_id += 1
            subs.append({"subscription_id": f"SUB-{sub_id}", "account_id": account_id, "started_on": current_start, "ended_on": None, "mrr": mrr, "currency": currency})

    for k in range(12):
        accounts.append({"id": f"ACC-9{k:04d}", "account_name": f"TEST - internal demo {k}", "segment": "SMB", "billing_country": "BE", "industry": "Technology", "created_at": START})
        sub_id += 1
        subs.append({"subscription_id": f"SUB-{sub_id}", "account_id": f"ACC-9{k:04d}", "started_on": START, "ended_on": None, "mrr": 999.0, "currency": "EUR"})

    opps_df = pd.DataFrame(opps)
    stale = opps_df[opps_df.stage == "won"].sample(frac=0.03, random_state=seed).assign(stage="open", closed_at=None)
    stale["_loaded_at"] = stale["created_at"]
    opps_df = pd.concat([opps_df, stale], ignore_index=True).sample(frac=1, random_state=seed).reset_index(drop=True)

    return {
        "crm_accounts": pd.DataFrame(accounts),
        "crm_opportunities": opps_df,
        "marketing_touches": pd.DataFrame(touches),
        "billing_subscriptions": pd.DataFrame(subs),
        "billing_invoices": pd.DataFrame(invoices),
        "product_usage_monthly": pd.DataFrame(usage),
    }


def write_seeds() -> None:
    seeds = HERE / "seeds"
    seeds.mkdir(exist_ok=True)
    pd.DataFrame({"currency": list(PLAN_FX), "eur_per_unit": list(PLAN_FX.values())}).to_csv(seeds / "plan_fx_rates.csv", index=False)
    rows = [{"channel_raw": raw.strip().lower(), "channel": channel} for channel, spec in CHANNELS.items() for raw in spec["raw"]]
    pd.DataFrame(rows).drop_duplicates().to_csv(seeds / "channel_mapping.csv", index=False)
    pd.DataFrame({"month_start": month_starts().strftime("%Y-%m-%d")}).to_csv(seeds / "months.csv", index=False)


def main() -> Path:
    tables = build()
    write_seeds()
    DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB), config={"storage_compatibility_version": STORAGE_VERSION})
    con.execute("CREATE SCHEMA raw")
    for name, df in tables.items():
        for col in df.columns:
            if col.endswith("_at") or col.endswith("_on") or col in ("month", "invoice_date"):
                df[col] = pd.to_datetime(df[col])
        con.register("df", df)
        con.execute(f"CREATE TABLE raw.{name} AS SELECT * FROM df")
        con.unregister("df")
        print(f"raw.{name:24} {len(df):>7,} rows")
    con.close()
    return DB


if __name__ == "__main__":
    main()
