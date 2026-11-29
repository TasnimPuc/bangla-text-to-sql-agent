"""SQL helpers: Bangla digits, SQL extraction from model output, read-only validation + execution, result matching."""
from __future__ import annotations

import re
import sqlite3
import time

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
EN_TO_BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex)\b", re.I)


def bn_to_en_digits(s: str) -> str:
    return s.translate(BN_DIGITS)


def en_to_bn_digits(s: str) -> str:
    return s.translate(EN_TO_BN)


def extract_sql(text: str) -> str:
    """First ```sql``` block, else the first SELECT/WITH statement in the text."""
    m = re.search(r"```(?:sql|sqlite)?\s*(.*?)```", text, re.S | re.I)
    s = m.group(1) if m else text
    m = re.search(r"\b(with|select)\b.*", s, re.S | re.I)
    s = m.group(0) if m else s
    s = s.strip().split(";")[0].strip()
    return bn_to_en_digits(s)


def tables_of(con):
    return {r[0].lower() for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}


def check(sql: str, con) -> str | None:
    """None if the query looks safe and valid, else an error message for the repair step."""
    if not sql:
        return "empty query"
    if not re.match(r"^\s*(select|with)\b", sql, re.I):
        return "only a single SELECT (or WITH ... SELECT) query is allowed"
    if FORBIDDEN.search(re.sub(r"'[^']*'", "''", sql)):
        return "query contains a forbidden keyword (read-only access)"
    try:
        import sqlglot
        sqlglot.parse_one(sql, read="sqlite")
    except Exception as e:                                  # parser not installed or parse error
        if type(e).__name__ != "ModuleNotFoundError":
            return f"syntax error: {str(e).splitlines()[0][:200]}"
    try:
        con.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()
    except sqlite3.Error as e:
        return f"{type(e).__name__}: {e}"
    return None


class _Conn(sqlite3.Connection):
    """sqlite3 connection that can carry the query-timeout clock."""


def connect_ro(path, timeout_s: float = 10.0):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False, factory=_Conn)
    con.execute("PRAGMA query_only = ON")
    t0 = [time.time()]

    def guard():
        return 1 if time.time() - t0[0] > timeout_s else 0
    con.set_progress_handler(guard, 10_000)
    con._t0 = t0                                              # reset before each query
    return con


def execute(con, sql: str, max_rows: int = 50):
    """-> (columns, rows, error). Read-only, time-limited, row-capped."""
    try:
        con._t0[0] = time.time()
        cur = con.execute(sql)
        rows = cur.fetchmany(max_rows + 1)
        cols = [d[0] for d in cur.description or []]
        return cols, [tuple(r) for r in rows[:max_rows]], None if len(rows) <= max_rows else None
    except sqlite3.Error as e:
        return [], [], f"{type(e).__name__}: {e}"


def _norm(v):
    if isinstance(v, float):
        return round(v, 2)
    if isinstance(v, int):
        return round(float(v), 2)
    return str(v).strip() if v is not None else None


def match(gold_rows, pred_rows, ordered: bool, strict: bool = False) -> bool:
    """Execution match. Relaxed (default): every gold column must appear among the predicted columns
    (extra columns allowed); rows compared in order if the gold query is ordered, else as multisets."""
    g = [tuple(_norm(v) for v in r) for r in gold_rows]
    p = [tuple(_norm(v) for v in r) for r in pred_rows]
    if len(g) != len(p):
        return False
    if not g:
        return True
    if strict:
        return g == p if ordered else sorted(map(repr, g)) == sorted(map(repr, p))
    gc, pc = list(zip(*g)), list(zip(*p))
    if ordered:
        return all(any(c == q for q in pc) for c in gc)
    key = lambda col: sorted(map(repr, col))
    if not all(any(key(c) == key(q) for q in pc) for c in gc):
        return False
    if len(gc) == 1:
        return True
    # several gold columns: some choice of predicted columns must reproduce the gold rows
    import itertools
    for combo in itertools.permutations(range(len(pc)), len(gc)):
        if sorted(repr(tuple(r[i] for i in combo)) for r in p) == sorted(map(repr, g)):
            return True
    return False


def is_ordered(sql: str) -> bool:
    return bool(re.search(r"\border\s+by\b", sql, re.I)) and not re.search(r"\blimit\s+1\b", sql, re.I)


def numbers_in(text: str):
    t = bn_to_en_digits(text).replace(",", "")
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", t)]


def answer_faithful(answer: str, rows) -> bool | None:
    """For small numeric results: does the answer text contain every number of the result (rounded)?"""
    vals = [v for r in rows[:3] for v in r if isinstance(v, (int, float))]
    if not vals or len(rows) > 3:
        return None
    got = numbers_in(answer)
    ok = lambda v: any(abs(g - v) <= max(0.51, 0.006 * abs(v)) or abs(g - round(v)) < 1e-9 for g in got)
    return all(ok(v) for v in vals)
