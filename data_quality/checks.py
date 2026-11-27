from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

SEVERITY_WEIGHT = {"critical": 3, "major": 2, "minor": 1}


@dataclass
class Finding:
    table: str
    rule_id: str
    column: str
    check: str
    severity: str
    failed_rows: int
    total_rows: int
    examples: list

    @property
    def pass_rate(self) -> float:
        return 1 - self.failed_rows / max(self.total_rows, 1)


def gtin_valid(value) -> bool:
    s = str(value)
    if not s.isdigit() or len(s) not in (8, 12, 13, 14):
        return False
    body, check = [int(c) for c in s[:-1]], int(s[-1])
    total = sum(d * (3 if (len(body) - i) % 2 else 1) for i, d in enumerate(body))
    return (10 - total % 10) % 10 == check


def _mask(df: pd.DataFrame, rule: dict, tables: dict[str, pd.DataFrame]) -> pd.Series:
    col = df[rule["column"]]
    check = rule["check"]
    if check == "not_null":
        return col.isna() | (col.astype(str).str.strip() == "")
    if check == "unique":
        return col.notna() & col.duplicated(keep=False)
    if check == "regex":
        return col.notna() & ~col.astype(str).str.match(rule["pattern"])
    if check == "range":
        num = pd.to_numeric(col, errors="coerce")
        return num.isna() | (num < rule["min"]) | (num > rule["max"])
    if check == "allowed_values":
        return ~col.isin(rule["values"])
    if check == "foreign_key":
        ref_table, ref_col = rule["reference"].split(".")
        return ~col.isin(tables[ref_table][ref_col])
    if check == "gtin_checksum":
        return col.notna() & ~col.map(gtin_valid)
    if check == "required_if":
        applies = df[rule["condition_column"]].isin(rule["condition_values"])
        return applies & (col.isna() | (col.astype(str).str.strip() == ""))
    raise ValueError(f"Unknown check: {check}")


def run_checks(tables: dict[str, pd.DataFrame], config: dict) -> list[Finding]:
    findings = []
    for table, spec in config.items():
        df = tables[table]
        for rule in spec["rules"]:
            mask = _mask(df, rule, tables)
            examples = df.loc[mask, spec["key"]].head(5).tolist()
            findings.append(Finding(table, rule["id"], rule["column"], rule["check"], rule["severity"], int(mask.sum()), len(df), examples))
    return findings


def quality_score(findings: list[Finding]) -> float:
    weights = [SEVERITY_WEIGHT[f.severity] for f in findings]
    return sum(w * f.pass_rate for w, f in zip(weights, findings)) / sum(weights)
