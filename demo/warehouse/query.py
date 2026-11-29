#!/usr/bin/env python3
"""Read-only SQL against Lumen's demo warehouse (built by build.py).

    python3 query.py "select * from analytics.fct_nrr_monthly_v2 order by month desc limit 3"
    python3 query.py --tables          list every table with its columns and row count

Schemas work as in Snowflake (`analytics.fct_arr_daily`, `raw_stripe.invoices`, ...). A few Snowflake
functions are emulated so certified SQL runs as written: last_day(d), dateadd(part, n, d),
datediff(part, a, b) and date_trunc(part, d). Results print as an aligned table, at most 200 rows.
"""
from __future__ import annotations

import datetime as dt
import functools
import os
import re
import sqlite3
import sys
from pathlib import Path

BUILD = Path(os.environ.get("LUMEN_WAREHOUSE", Path(__file__).resolve().parent / "build"))
SCHEMAS = ["analytics", "raw_stripe", "raw_salesforce", "raw_pigment", "raw_netsuite", "raw_events"]
MAX_ROWS = 200


def _d(v) -> dt.date:
    return dt.date.fromisoformat(str(v)[:10])


def _add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
    return dt.date(y, m, min(d.day, (nxt - dt.timedelta(days=1)).day))


@functools.lru_cache(maxsize=4096)
def last_day(v, part="month"):
    if v is None:
        return None
    d = _d(v)
    return (_add_months(dt.date(d.year, d.month, 1), 1) - dt.timedelta(days=1)).isoformat()


@functools.lru_cache(maxsize=4096)
def dateadd(part, n, v):
    if v is None:
        return None
    d, part, n = _d(v), str(part).lower().rstrip("s"), int(n)
    if part == "day":
        return (d + dt.timedelta(days=n)).isoformat()
    if part == "week":
        return (d + dt.timedelta(weeks=n)).isoformat()
    if part == "month":
        return _add_months(d, n).isoformat()
    if part == "quarter":
        return _add_months(d, 3 * n).isoformat()
    if part == "year":
        return _add_months(d, 12 * n).isoformat()
    raise ValueError(f"dateadd: unsupported part {part!r}")


def datediff(part, a, b):
    a, b, part = _d(a), _d(b), str(part).lower().rstrip("s")
    if part == "day":
        return (b - a).days
    if part == "month":
        return (b.year - a.year) * 12 + b.month - a.month
    if part == "year":
        return b.year - a.year
    raise ValueError(f"datediff: unsupported part {part!r}")


def date_trunc(part, v):
    d, part = _d(v), str(part).lower()
    if part == "month":
        return dt.date(d.year, d.month, 1).isoformat()
    if part == "quarter":
        return dt.date(d.year, 3 * ((d.month - 1) // 3) + 1, 1).isoformat()
    if part == "year":
        return dt.date(d.year, 1, 1).isoformat()
    if part == "week":
        return (d - dt.timedelta(days=d.weekday())).isoformat()
    return d.isoformat()


# Snowflake lets the date part be a bare word: dateadd(month, -12, d). Quote it for SQLite.
BARE_PART = re.compile(r"\b(dateadd|datediff|date_trunc)\s*\(\s*([a-z_]+)\s*,", re.I)


def connect() -> sqlite3.Connection:
    main = BUILD / "analytics.db"
    if not main.exists():
        sys.exit(f"No warehouse at {BUILD}. Build it first: python3 demo/warehouse/build.py")
    db = sqlite3.connect(":memory:")  # temp tables and CTEs live here; the warehouse itself is read-only
    for s in SCHEMAS:
        db.execute(f"attach database 'file:{BUILD / (s + '.db')}?mode=ro' as {s}")
    db.create_function("last_day", 1, last_day, deterministic=True)
    db.create_function("last_day", 2, last_day, deterministic=True)
    db.create_function("dateadd", 3, dateadd, deterministic=True)
    db.create_function("datediff", 3, datediff, deterministic=True)
    db.create_function("date_trunc", 2, date_trunc, deterministic=True)
    return db


def fmt(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, float):
        return f"{v:,.2f}" if abs(v) >= 1000 else f"{v:.6g}"
    return str(v)


def run(sql: str) -> None:
    db = connect()
    sql = BARE_PART.sub(lambda m: f"{m.group(1)}('{m.group(2)}',", sql)
    cur = db.execute(sql)
    if cur.description is None:
        print("(no rows)")
        return
    cols = [c[0] for c in cur.description]
    rows = cur.fetchmany(MAX_ROWS + 1)
    more = len(rows) > MAX_ROWS
    rows = [[fmt(v) for v in r] for r in rows[:MAX_ROWS]]
    w = [max([len(c)] + [len(r[i]) for r in rows]) for i, c in enumerate(cols)]
    print(" | ".join(c.ljust(w[i]) for i, c in enumerate(cols)))
    print("-+-".join("-" * x for x in w))
    for r in rows:
        print(" | ".join(v.ljust(w[i]) for i, v in enumerate(r)))
    print(f"({len(rows)} rows{', truncated: add a limit or aggregate' if more else ''})")


def tables() -> None:
    db = connect()
    for s in SCHEMAS:
        names = [r[0] for r in db.execute(f"select name from {s}.sqlite_master where type='table' order by name")]
        for t in names:
            cols = [r[1] for r in db.execute(f"pragma {s}.table_info({t})")]
            n = db.execute(f"select count(*) from {s}.{t}").fetchone()[0]
            print(f"{s}.{t}  ({n:,} rows)\n    " + ", ".join(cols))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--tables":
        tables()
    elif len(sys.argv) == 2:
        try:
            run(sys.argv[1])
        except sqlite3.Error as e:
            sys.exit(f"SQL error: {e}")
    else:
        sys.exit(__doc__)
