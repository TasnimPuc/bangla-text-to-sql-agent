"""Bangla Text-to-SQL agent.

    question -> [generate SQL] -> [check + execute (read-only)] --error--> [repair] -> (check again, max N)
                                            \\--ok--> [answer in Bangla]

The same node functions are wired as a LangGraph StateGraph (interactive use, app) and run batched over many
questions (benchmark), so both paths behave identically."""
from __future__ import annotations

import time
from typing import Optional, TypedDict

from . import sqltools
from .shopdb import SCHEMA_TEXT

SYSTEM_SQL = """You are an expert SQLite analyst for a Bangladeshi super-shop chain. Users ask in Bangla (sometimes Banglish).
Write exactly ONE SQLite SELECT query that answers the question.
Rules: today's date is {today}; never use date('now') - use date literals computed from {today}. "গত মাস" = the previous
calendar month, "এ মাস"/"চলতি মাস" = the current month so far, "এ বছর" = the current year so far, "গত বছর" = the previous
calendar year. Text values in the data are in Bangla exactly as listed. Return only the SQL in a ```sql``` block.

{schema}"""
SYSTEM_ANSWER = """তুমি একটি সুপারশপের ডেটা সহকারী। প্রশ্ন, SQL ও ফলাফল দেখে বাংলায় এক বা দুই বাক্যে উত্তর দাও।
ফলাফলের সংখ্যাগুলো ঠিক রাখো (দশমিকের পর সর্বোচ্চ ২ ঘর), টাকার অঙ্কের আগে ৳ লেখো। ফলাফলে যা নেই তা বানাবে না।"""


class State(TypedDict, total=False):
    question: str
    sql: str
    first_sql: str
    first_ok: bool
    first_rows: list
    error: Optional[str]
    attempts: int
    columns: list
    rows: list
    answer: str
    trace: list
    seconds: float


def sql_messages(question, today, schema=SCHEMA_TEXT):
    return [{"role": "system", "content": SYSTEM_SQL.format(today=today, schema=schema)},
            {"role": "user", "content": f"প্রশ্ন: {question}"}]


def repair_messages(s: State, today, schema=SCHEMA_TEXT):
    return [{"role": "system", "content": SYSTEM_SQL.format(today=today, schema=schema)},
            {"role": "user", "content": f"প্রশ্ন: {s['question']}\nআগের SQL:\n```sql\n{s['sql']}\n```\n"
                                        f"ত্রুটি: {s['error']}\nভুলটা ঠিক করে নতুন SQL দাও।"}]


def _rows_text(cols, rows, n=20):
    head = " | ".join(map(str, cols))
    body = "\n".join(" | ".join("" if v is None else (f"{v:.2f}" if isinstance(v, float) else str(v)) for v in r)
                     for r in rows[:n])
    return f"{head}\n{body}" + (f"\n... ({len(rows)} সারি)" if len(rows) > n else "")


def answer_messages(s: State):
    return [{"role": "system", "content": SYSTEM_ANSWER},
            {"role": "user", "content": f"প্রশ্ন: {s['question']}\nSQL: {s['sql']}\nফলাফল:\n{_rows_text(s['columns'], s['rows'])}"}]


def fallback_answer(s: State) -> str:
    if s.get("error"):
        return f"দুঃখিত, প্রশ্নটির জন্য সঠিক কোয়েরি বানাতে পারিনি ({s['error'][:120]})।"
    if not s["rows"]:
        return "কোনো ফলাফল পাওয়া যায়নি।"
    if len(s["rows"]) == 1 and len(s["rows"][0]) == 1:
        v = s["rows"][0][0]
        return "উত্তর: " + sqltools.en_to_bn_digits(f"{v:,.2f}" if isinstance(v, float) else str(v))
    return "ফলাফল:\n" + _rows_text(s["columns"], s["rows"], 10)


# ------------------------------------------------------------------ node logic (shared)
def do_check_execute(s: State, con, max_rows) -> State:
    err = sqltools.check(s["sql"], con)
    cols, rows = [], []
    if err is None:
        cols, rows, err = sqltools.execute(con, s["sql"], max_rows)
    s.update(error=err, columns=cols, rows=rows)
    s.setdefault("trace", []).append({"sql": s["sql"], "error": err})
    if "first_ok" not in s:
        s.update(first_ok=err is None, first_rows=rows)
    return s


def new_state(question) -> State:
    return State(question=question, attempts=0, trace=[])


# ------------------------------------------------------------------ LangGraph (single question)
def build_graph(llm, con, cfg, today=None, schema=SCHEMA_TEXT):
    from langgraph.graph import END, START, StateGraph
    today = today or cfg.today

    def generate(s: State):
        out = llm.generate([sql_messages(s["question"], today, schema)], cfg.max_new_tokens_sql)[0]
        sql = sqltools.extract_sql(out)
        return {"sql": sql, "first_sql": sql, "attempts": 0, "trace": []}

    def check_execute(s: State):
        s = dict(s)
        return do_check_execute(s, con, cfg.max_rows)

    def repair(s: State):
        out = llm.generate([repair_messages(s, today, schema)], cfg.max_new_tokens_sql)[0]
        return {"sql": sqltools.extract_sql(out), "attempts": s["attempts"] + 1}

    def answer(s: State):
        if s.get("error") or not s.get("rows"):
            return {"answer": fallback_answer(s)}
        out = llm.generate([answer_messages(s)], cfg.max_new_tokens_answer)[0].strip()
        return {"answer": out or fallback_answer(s)}

    def route(s: State):
        if s.get("error") and s["attempts"] < cfg.max_repairs:
            return "repair"
        return "answer"

    g = StateGraph(State)
    for name, fn in (("generate", generate), ("check_execute", check_execute), ("repair", repair), ("answer", answer)):
        g.add_node(name, fn)
    g.add_edge(START, "generate")
    g.add_edge("generate", "check_execute")
    g.add_conditional_edges("check_execute", route, {"repair": "repair", "answer": "answer"})
    g.add_edge("repair", "check_execute")
    g.add_edge("answer", END)
    return g.compile()


def ask(graph, question) -> State:
    t0 = time.time()
    s = graph.invoke({"question": question})
    s["seconds"] = time.time() - t0
    return s


# ------------------------------------------------------------------ batched (benchmark)
def run_batch(llm, con, questions, cfg, today=None, schema=SCHEMA_TEXT, answer=True):
    today = today or cfg.today
    t0 = time.time()
    states = [new_state(q) for q in questions]
    outs = llm.generate([sql_messages(s["question"], today, schema) for s in states], cfg.max_new_tokens_sql)
    for s, o in zip(states, outs):
        s["sql"] = s["first_sql"] = sqltools.extract_sql(o)
    pending = states
    for attempt in range(cfg.max_repairs + 1):
        for s in pending:
            do_check_execute(s, con, cfg.max_rows)
        pending = [s for s in pending if s["error"]]
        if not pending or attempt == cfg.max_repairs:
            break
        outs = llm.generate([repair_messages(s, today, schema) for s in pending], cfg.max_new_tokens_sql)
        for s, o in zip(pending, outs):
            s["sql"] = sqltools.extract_sql(o)
            s["attempts"] += 1
    ok = [s for s in states if not s["error"] and s["rows"]]
    if answer and ok:
        outs = llm.generate([answer_messages(s) for s in ok], cfg.max_new_tokens_answer)
        for s, o in zip(ok, outs):
            s["answer"] = o.strip() or fallback_answer(s)
    for s in states:
        s.setdefault("answer", fallback_answer(s))
        s["seconds"] = (time.time() - t0) / max(len(states), 1)
    return states
