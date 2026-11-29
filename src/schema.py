"""Schema description for any SQLite file (used when you upload your own database in the app)."""
from __future__ import annotations


def describe(con, sample_values: int = 5) -> str:
    lines = ["Tables (SQLite):"]
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        cols = con.execute(f"PRAGMA table_info('{t}')").fetchall()
        desc = []
        for c in cols:
            name, typ = c[1], (c[2] or "").upper()
            hint = ""
            if "CHAR" in typ or "TEXT" in typ or not typ:
                vals = [r[0] for r in con.execute(f"SELECT DISTINCT \"{name}\" FROM \"{t}\" WHERE \"{name}\" IS NOT NULL "
                                                  f"LIMIT {sample_values + 1}")]
                if 0 < len(vals) <= sample_values:
                    hint = " [" + "/".join(map(str, vals)) + "]"
            desc.append(f"{name}{hint}")
        lines.append(f"{t}({', '.join(desc)})")
    return "\n".join(lines)
