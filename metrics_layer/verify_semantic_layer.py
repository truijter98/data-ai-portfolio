from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import shutil
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

import duckdb

HERE = Path(__file__).parent
CUBE_URL = os.environ.get("CUBE_URL", "http://localhost:4000")
SECRET = os.environ.get("CUBEJS_API_SECRET", "local-demo-secret")
SQL_HOST = os.environ.get("CUBE_SQL_HOST", "localhost")
SQL_PORT = int(os.environ.get("CUBE_SQL_PORT", "15432"))
SQL_PASSWORD = os.environ.get("CUBEJS_SQL_PASSWORD", "local-demo-password")
LATEST = "2026-11-01"


def token(**claims) -> str:
    def part(obj) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj, separators=(",", ":")).encode()).rstrip(b"=").decode()

    head = f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part(claims)}"
    signature = hmac.new(SECRET.encode(), head.encode(), hashlib.sha256).digest()
    return f"{head}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"


def cube(query: dict, **claims) -> list[dict]:
    url = f"{CUBE_URL}/cubejs-api/v1/load?" + urllib.parse.urlencode({"query": json.dumps(query)})
    request = urllib.request.Request(url, headers={"Authorization": token(**claims)})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return [{"error": json.loads(exc.read()).get("error", str(exc))}]
    return body.get("data", [{"error": body.get("error")}])


def denied(rows: list[dict]) -> bool:
    return not rows or "error" in rows[0] or all(v is None for v in rows[0].values())


def month_filter(view: str) -> list[dict]:
    return [{"member": f"{view}.month", "operator": "inDateRange", "values": [LATEST, "2026-11-30"]}]


def sql_api(user: str, sql: str, password: str = SQL_PASSWORD):
    import pg8000.native

    try:
        con = pg8000.native.Connection(user=user, password=password, host=SQL_HOST, port=SQL_PORT, database="db")
    except Exception:
        return "refused"
    try:
        return con.run(sql)[0][0]
    finally:
        con.close()


def sql_api_checks(one) -> list[tuple[str, object, object]]:
    try:
        import pg8000.native
    except ImportError:
        return []
    latest = f"SELECT MEASURE(arr) FROM revenue WHERE month >= '{LATEST}' AND month < '2026-12-01'"
    return [
        ("SQL API, as a BI tool connects (finance): ARR", round(float(sql_api("finance", latest)), 2), round(one(f"select sum(arr) from marts.fct_arr_monthly where month = '{LATEST}'"), 2)),
        ("SQL API as gtm on receivables: nothing returned", sql_api("gtm", "SELECT MEASURE(outstanding) FROM receivables") is None, True),
        ("SQL API with a wrong password: refused", sql_api("finance", "SELECT 1", password="wrong"), "refused"),
        ("SQL API as an unknown user: refused", sql_api("intern", "SELECT 1"), "refused"),
    ]


def checks(con: duckdb.DuckDBPyConnection) -> list[tuple[str, object, object]]:
    one = lambda sql: con.execute(sql).fetchall()[0][0]
    out = []

    for group in ("finance", "gtm"):
        row = cube({"measures": ["revenue.arr", "revenue.net_revenue_retention", "revenue.customers"], "filters": month_filter("revenue")}, groups=[group])[0]
        out.append((f"ARR, latest month, asked as {group}", round(float(row["revenue.arr"]), 2), round(one(f"select sum(arr) from marts.fct_arr_monthly where month = '{LATEST}'"), 2)))
        if group == "finance":
            out.append(("Net revenue retention", round(float(row["revenue.net_revenue_retention"]), 4), round(one(f"select sum(arr_from_customers_12m_ago) / sum(arr_12m_ago) from marts.fct_arr_monthly where month = '{LATEST}'"), 4)))
            out.append(("Customers", int(row["revenue.customers"]), one(f"select count(*) from marts.fct_arr_monthly where month = '{LATEST}' and arr > 0")))

    bridge = cube({"measures": ["revenue.opening_arr", "revenue.net_new_arr", "revenue.arr"], "filters": month_filter("revenue")}, groups=["finance"])[0]
    out.append(("Bridge: opening + net new = closing", round(float(bridge["revenue.opening_arr"]) + float(bridge["revenue.net_new_arr"]), 2), round(float(bridge["revenue.arr"]), 2)))

    rows = cube({"measures": ["sales_pipeline.win_rate"], "dimensions": ["sales_pipeline.first_touch_channel"], "filters": [{"member": "sales_pipeline.opportunity_type", "operator": "equals", "values": ["new"]}]}, groups=["gtm"])
    from_cube = {r["sales_pipeline.first_touch_channel"]: round(float(r["sales_pipeline.win_rate"]), 4) for r in rows}
    from_sql = dict(con.execute("select first_touch_channel, round(avg(case when is_closed then cast(is_won as int) end), 4) from marts.fct_pipeline where opportunity_type = 'new' group by 1").fetchall())
    out.append(("Win rate per channel (6 values)", from_cube, from_sql))

    regional = cube({"measures": ["sales_pipeline.pipeline_created"]}, groups=["regional_sales"], country="GB")[0]
    out.append(("Row-level: regional sales (GB) sees only GB pipeline", round(float(regional["sales_pipeline.pipeline_created"]), 2), round(one("select sum(amount_eur) from marts.fct_pipeline where country = 'GB'"), 2)))

    out.append(("Receivables asked as gtm: nothing returned", denied(cube({"measures": ["receivables.outstanding"]}, groups=["gtm"])), True))
    allowed = cube({"measures": ["receivables.outstanding"]}, groups=["finance"])[0]
    out.append(("Receivables asked as finance", round(float(allowed["receivables.outstanding"]), 2), round(one("select sum(amount_eur) from marts.fct_invoices where is_outstanding"), 2)))
    names = {"measures": ["revenue.arr"], "dimensions": ["revenue.account_name"], "limit": 1}
    out.append(("Customer names in revenue asked as gtm: nothing returned", denied(cube(names, groups=["gtm"])), True))
    out.append(("Customer names in revenue asked as finance: returned", not denied(cube(names, groups=["finance"])), True))
    out.append(("No group at all: nothing returned", denied(cube({"measures": ["revenue.arr"]})), True))
    out += sql_api_checks(one)
    return out


def main() -> int:
    snapshot = Path(tempfile.mkdtemp()) / "warehouse.duckdb"
    shutil.copy(HERE / "warehouse.duckdb", snapshot)
    con = duckdb.connect(str(snapshot), read_only=True)
    failed = 0
    print(f"{'Check':58} {'Semantic layer':>18} {'Warehouse':>18}")
    for name, a, b in checks(con):
        ok = a == b
        failed += not ok
        show = lambda v: (f"{v:.4f}" if abs(v) < 2 else f"{v:,.2f}") if isinstance(v, float) else ("6 match" if isinstance(v, dict) and ok else str(v))
        print(f"{'OK  ' if ok else 'FAIL'} {name:53} {show(a):>18} {show(b):>18}")
    print("\nAll checks passed: one definition, one number." if not failed else f"\n{failed} check(s) failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
