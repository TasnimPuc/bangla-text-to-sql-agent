"""demo database -> synthetic training pairs -> LoRA fine-tune of the small model (resumable) -> benchmark of
small / small+LoRA / big zero-shot through the agent (cached per system) -> LangGraph demo -> .pth + report."""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")   # less fragmentation on a 16 GB T4

import pandas as pd

from . import evaluate, report, shopdb, sqltools
from .agent import ask, build_graph
from .config import Config
from .finetune import history

log = logging.getLogger("text2sql")
DEMO = ["গত মাসে সবচেয়ে বেশি বিক্রি কোনটা?", "চট্টগ্রামে এ বছর কোন পেমেন্ট পদ্ধতি সবচেয়ে বেশি ব্যবহার হয়েছে?",
        "২০২৫ সালে দুগ্ধজাত পণ্যের বিক্রি কোন মাসে সবচেয়ে কম ছিল?"]


def _hf_token(cfg):
    try:
        from kaggle_secrets import UserSecretsClient
        return UserSecretsClient().get_secret(cfg.hf_token_secret)
    except Exception:
        return os.environ.get(cfg.hf_token_secret)


def run(cfg: Config, llm_factory=None) -> dict:
    t0 = time.time()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)
    for noisy in ("httpx", "httpcore", "huggingface_hub", "urllib3", "filelock", "matplotlib", "PIL", "transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    out = Path(cfg.work_dir)
    for d in ("figures", "model", "report", "tables"):
        (out / d).mkdir(parents=True, exist_ok=True)
    store = None
    if cfg.project_id or cfg.local_store:
        from .store import make_store
        store = make_store(cfg)

    # %% Demo database | "দেশি বাজার" super-shop chain: 9 branches in 6 districts, ~80 k orders since 2024 (SQLite, deterministic). The 49 benchmark gold queries are checked against it.
    # show: pd.DataFrame([db_stats])
    db = shopdb.build(out / "data" / "shop.db", cfg)
    db_stats = shopdb.stats(db)
    con = sqltools.connect_ro(db)
    gold = evaluate.gold_results(con)

    # %% Training pairs | Synthetic Bangla question -> SQL pairs (templates x products / districts / periods x phrasings), all executed on the database; benchmark questions are excluded.
    # show: pairs_df.template.value_counts().rename("pairs").to_frame().T
    # show: pairs_df.sample(5, random_state=0)[["question", "sql"]]
    from .synth import make_pairs
    pairs = make_pairs(cfg, cfg.n_train_pairs, con)
    pairs_df = pd.DataFrame(pairs)
    pairs_df.to_json(out / "data" / "train_pairs.jsonl", orient="records", lines=True, force_ascii=False)

    # %% LoRA fine-tune (resumable) | The small model learns the agent's exact SQL prompt; loss only on the SQL. The full state goes to the bucket every few steps, so a stopped session continues mid-epoch.
    # show: history(out / "lora").tail(10)
    adapter = None
    if "small+lora" in cfg.evaluate_models:
        from .finetune import train
        adapter = train(cfg, pairs, out / "lora", store)
        if adapter is None:
            return {"status": "paused: LoRA checkpoint saved to the bucket - Run All again to continue"}

    # %% Benchmark through the agent | Each system answers the 49 hand-written questions: SQL -> check -> run -> repair (max 2) -> Bangla answer. Results are cached per system in the bucket.
    # show: summ
    # show: tags
    if llm_factory is None:
        from .llm import HFChat

        def llm_factory(name):
            if name == "big":
                return HFChat(cfg.big_model, load_4bit=cfg.big_4bit, batch=cfg.gen_batch)
            return HFChat(cfg.small_model, adapter=str(adapter) if name == "small+lora" else None, batch=cfg.gen_batch)
    results, demo = [], []
    demo_sys = "small+lora" if "small+lora" in cfg.evaluate_models else cfg.evaluate_models[-1]
    for name in cfg.evaluate_models:
        f = out / "tables" / f"bench_{name.replace('+', '_')}.csv"
        key = f"bench/{cfg.run_name}/{f.name}"
        if not f.exists() and store is not None and name != "small+lora":
            store.get(key, f)
        if f.exists() and name != demo_sys:
            results.append(pd.read_csv(f))
            continue
        llm = llm_factory(name)
        r = evaluate.run_system(name, llm, con, cfg, gold)
        r.to_csv(f, index=False)
        if store is not None:
            store.put(f, key)
        results.append(r)
        if name == demo_sys:
            g = build_graph(llm, con, cfg)
            for q in DEMO:
                s = ask(g, q)
                demo.append(dict(question=q, sql=s["sql"], repairs=s["attempts"], answer=s["answer"],
                                 rows=str(s["rows"][:3])[:160], seconds=round(s["seconds"], 1)))
        llm.close()
    res = pd.concat(results, ignore_index=True)
    summ, tags = evaluate.summarise(res), evaluate.by_tag(res)
    res.to_csv(out / "tables" / "benchmark_all.csv", index=False)
    report.bars(summ, out / "figures" / "accuracy.png")

    # %% LangGraph demo | The compiled graph (generate -> check/execute -> repair -> answer) on free-form questions, with the system used in the app.
    # show: demo_df
    demo_df = pd.DataFrame(demo)
    demo_df.to_csv(out / "tables" / "demo.csv", index=False)

    # %% Export + report | LoRA adapter (`.pth` + PEFT folder), tables, report; optional Hub upload; copy to the bucket.
    md = out / "model"
    if adapter is not None:
        import shutil
        shutil.copy(out / "lora" / "bangla_sql_lora.pth", md / "bangla_sql_lora.pth")
        shutil.copytree(adapter, md / "adapter", dirs_exist_ok=True)
    summary = dict(db=db_stats, pairs=len(pairs), summary=summ.to_dict("records"), demo=demo,
                   runtime_min=round((time.time() - t0) / 60, 1), config=cfg.to_dict())
    (out / "metrics.json").write_text(json.dumps(summary, indent=1, default=str, ensure_ascii=False))
    report.build(out, summary, summ, tags, res, demo_df)
    tok_hf = _hf_token(cfg)
    if tok_hf and (cfg.hub_model_repo or cfg.hub_space_repo):
        from .hub import push_all
        summary["hub"] = push_all(cfg, out, tok_hf)
    if store is not None:
        store.put_dir(out / "report", f"runs/{cfg.run_name}/report")
        if (md / "bangla_sql_lora.pth").exists():
            store.put(md / "bangla_sql_lora.pth", f"runs/{cfg.run_name}/model/bangla_sql_lora.pth")
    log.info("DONE in %.1f min | %s", summary["runtime_min"],
             dict(zip(summ.system, summ.exec_acc_final.round(3))))
    return summary
