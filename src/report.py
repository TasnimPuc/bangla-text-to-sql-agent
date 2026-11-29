from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pandas as pd


def _t(df):
    f = lambda v: "–" if isinstance(v, float) and np.isnan(v) else (f"{v:.3f}" if isinstance(v, float) else
                                                                    str(v).replace("|", "\\|").replace("\n", " "))
    return "\n".join(["| " + " | ".join(map(str, df.columns)) + " |", "|" + "---|" * len(df.columns)] +
                     ["| " + " | ".join(f(v) for v in r) + " |" for r in df.itertuples(index=False)])


def bars(summ, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x = np.arange(len(summ))
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for i, (c, lbl) in enumerate((("exec_acc_first", "first try"), ("exec_acc_final", "after repair (agent)"),
                                  ("exec_acc_strict", "strict match"))):
        ax.bar(x + (i - 1) * 0.27, summ[c], 0.27, label=lbl)
    ax.set_xticks(x, summ.system); ax.set_ylim(0, 1); ax.set_ylabel("execution accuracy")
    ax.set_title("Bangla Text-to-SQL benchmark (49 questions)"); ax.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def build(out: Path, s, summ, tags, res, demo) -> str:
    rep = out / "report"
    (rep / "figures").mkdir(parents=True, exist_ok=True)
    for f in (out / "figures").glob("*.png"):
        shutil.copy(f, rep / "figures" / f.name)
    cfg = s["config"]
    best = summ.sort_values("exec_acc_final", ascending=False).system.iloc[0]
    fails = res[(res.system == best) & ~res.final_match][["id", "tag", "question", "final_sql", "error"]]
    ex = res[(res.system == best) & res.final_match].head(6)[["question", "final_sql", "answer"]]
    names = {"small": cfg["small_model"], "small+lora": cfg["small_model"] + " + LoRA (ours)",
             "big": cfg["big_model"] + (" (4-bit)" if cfg["big_4bit"] else "")}
    md = f"""# Results — Bangla Text-to-SQL agent (LangGraph + SQLite)

Database: demo super-shop chain ({s['db']['orders']:,} orders, {s['db']['order_items']:,} order lines,
{s['db']['first_day']} → {s['db']['last_day']}), "today" = {cfg['today']}. Benchmark: 49 hand-written Bangla
questions (incl. Banglish and Bangla numerals) with gold SQL. Training: {s['pairs']:,} synthetic template pairs
(benchmark questions excluded).

Systems: {'; '.join(f'`{k}` = {v}' for k, v in names.items() if k in set(summ.system))}.

{_t(summ)}

`exec_acc_first` = first SQL already returns the gold result; `exec_acc_final` = after the agent's check/repair
loop (max {cfg['max_repairs']} repairs); `strict` = no extra columns allowed; `answer_faithful` = the Bangla answer
contains the result numbers (questions with ≤ 3 numeric values).

![accuracy](figures/accuracy.png)

Accuracy after repair by question type:

{_t(tags)}

## LangGraph demo (free-form questions)
{_t(demo) if len(demo) else '–'}

## Examples ({best})
{_t(ex)}

## Remaining errors ({best})
{_t(fails) if len(fails) else 'none'}

---
Runtime {s['runtime_min']} min. The database is synthetic; results on a real schema need a schema description and
some domain questions of its own.
"""
    (rep / "REPORT.md").write_text(md, encoding="utf-8")
    for n in ("benchmark_all", "demo"):
        if (out / "tables" / f"{n}.csv").exists():
            shutil.copy(out / "tables" / f"{n}.csv", rep / f"{n}.csv")
    return md
