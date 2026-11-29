"""Benchmark runner: execution accuracy (first try and after repair), strict vs relaxed, answer faithfulness."""
from __future__ import annotations

import pandas as pd

from . import sqltools
from .agent import run_batch
from .benchmark import items


def gold_results(con, max_rows=1000):
    out = {}
    for it in items():
        cols, rows, err = sqltools.execute(con, it["sql"], max_rows)
        if err:
            raise RuntimeError(f"gold SQL of {it['id']} fails: {err}")
        out[it["id"]] = rows
    return out


def run_system(name, llm, con, cfg, gold) -> pd.DataFrame:
    its = items()
    states = run_batch(llm, con, [i["question"] for i in its], cfg)
    rows = []
    for it, s in zip(its, states):
        g, ordered = gold[it["id"]], sqltools.is_ordered(it["sql"])
        final = s["rows"] if not s["error"] else None
        first = s.get("first_rows") if s.get("first_ok") else None
        ok = final is not None and sqltools.match(g, final, ordered)
        rows.append(dict(system=name, id=it["id"], tag=it["tag"], question=it["question"], gold_sql=it["sql"],
                         first_sql=s.get("first_sql", ""), final_sql=s["sql"], attempts=s["attempts"],
                         first_valid=bool(s.get("first_ok")), first_match=first is not None and sqltools.match(g, first, ordered),
                         final_valid=s["error"] is None, final_match=ok,
                         strict_match=final is not None and sqltools.match(g, final, ordered, strict=True),
                         error=s["error"], answer=s["answer"],
                         faithful=sqltools.answer_faithful(s["answer"], final) if ok else None,
                         sec_per_q=round(s["seconds"], 2)))
    return pd.DataFrame(rows)


def summarise(res: pd.DataFrame) -> pd.DataFrame:
    g = res.groupby("system", sort=False)
    out = g.agg(questions=("id", "count"), valid_sql_first=("first_valid", "mean"), exec_acc_first=("first_match", "mean"),
                exec_acc_final=("final_match", "mean"), exec_acc_strict=("strict_match", "mean"),
                repairs_used=("attempts", lambda a: (a > 0).mean()), sec_per_q=("sec_per_q", "mean")).reset_index()
    f = res.dropna(subset=["faithful"]).groupby("system", sort=False).faithful.agg(["mean", "count"]).reset_index()
    f.columns = ["system", "answer_faithful", "answer_checked"]
    return out.merge(f, on="system", how="left")


def by_tag(res: pd.DataFrame) -> pd.DataFrame:
    return res.pivot_table(index="tag", columns="system", values="final_match", aggfunc="mean").reset_index()
