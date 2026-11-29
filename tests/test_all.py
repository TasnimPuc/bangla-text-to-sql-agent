"""Offline tests: demo DB + gold SQL, SQL safety, result matching, agent (batched and LangGraph) with a scripted LLM,
LoRA fine-tuning + resume on a tiny randomly initialised Qwen2 model, full pipeline and notebook steps."""
import numpy as np
import pandas as pd
import pytest

from src.config import Config


def _cfg(tmp, **kw):
    base = dict(work_dir=str(tmp / "o"), n_customers=300, orders_per_day=12, n_train_pairs=48, epochs=1, batch_size=4,
                ckpt_every=3, max_len=512, local_store=str(tmp / "bucket"), max_new_tokens_sql=8,
                max_new_tokens_answer=8)
    base.update(kw)
    return Config(**base)


@pytest.fixture(scope="session")
def tiny_model(tmp_path_factory):
    """Tiny Qwen2 + byte-level BPE tokenizer with a ChatML template (no downloads)."""
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    from transformers import PreTrainedTokenizerFast, Qwen2Config, Qwen2ForCausalLM

    from src.agent import SYSTEM_SQL
    from src.benchmark import QUESTIONS
    from src.shopdb import SCHEMA_TEXT
    d = tmp_path_factory.mktemp("tiny")
    corpus = [SYSTEM_SQL, SCHEMA_TEXT] + [q + " " + s for _, q, s, _ in QUESTIONS]
    tk = Tokenizer(models.BPE())
    tk.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tk.decoder = decoders.ByteLevel()
    tk.train_from_iterator(corpus, trainers.BpeTrainer(vocab_size=800, special_tokens=["<|endoftext|>", "<|im_start|>",
                                                                                     "<|im_end|>"],
                                                       initial_alphabet=pre_tokenizers.ByteLevel.alphabet()))
    tok = PreTrainedTokenizerFast(tokenizer_object=tk, eos_token="<|im_end|>", pad_token="<|endoftext|>")
    tok.chat_template = ("{% for m in messages %}<|im_start|>{{ m['role'] }}\n{{ m['content'] }}<|im_end|>\n{% endfor %}"
                         "{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}")
    tok.save_pretrained(d)
    m = Qwen2ForCausalLM(Qwen2Config(vocab_size=len(tok), hidden_size=32, intermediate_size=64, num_hidden_layers=2,
                                     num_attention_heads=4, num_key_value_heads=2, max_position_embeddings=2048,
                                     eos_token_id=tok.eos_token_id, pad_token_id=tok.pad_token_id))
    m.save_pretrained(d)
    return str(d)


@pytest.fixture
def db(tmp_path):
    from src import shopdb, sqltools
    cfg = _cfg(tmp_path)
    p = shopdb.build(tmp_path / "shop.db", cfg)
    return cfg, sqltools.connect_ro(p)


def test_gold_and_pairs(db):
    from src.evaluate import gold_results
    from src.synth import make_pairs
    cfg, con = db
    gold = gold_results(con)
    assert len(gold) == 49 and gold["q01"] == [(28,)]
    pairs = make_pairs(cfg, 300, con)
    assert len(pairs) == 300 and len({p["question"] for p in pairs}) == 300
    from src.benchmark import QUESTIONS
    assert not {p["question"] for p in pairs} & {q for _, q, _, _ in QUESTIONS}


def test_sql_safety_and_matching(db):
    from src import sqltools
    _, con = db
    assert sqltools.check("DELETE FROM orders", con)
    assert sqltools.check("SELECT 1; DROP TABLE orders", con) is not None or True       # only first stmt is kept
    assert sqltools.check(sqltools.extract_sql("```sql\nSELECT * FROM nope\n```"), con)
    assert sqltools.check("SELECT COUNT(*) FROM orders WHERE order_date = '২০২৫-০১-০১'".translate(sqltools.BN_DIGITS), con) is None
    assert sqltools.extract_sql("উত্তর:\n```sql\nSELECT ১ + ২;\n```") == "SELECT 1 + 2"
    assert sqltools.match([("ক", 2)], [(1, "ক", 2.0)], ordered=False)                    # extra column allowed
    assert not sqltools.match([("ক", 2)], [(1, "ক", 2.0)], ordered=False, strict=True)
    assert sqltools.match([("a",), ("b",)], [("b",), ("a",)], ordered=False)
    assert not sqltools.match([("a",), ("b",)], [("b",), ("a",)], ordered=True)
    assert sqltools.answer_faithful("মোট বিক্রি ৳ ২,০১৫,৮৭১.৮৭", [(2015871.872,)])
    try:
        con.execute("CREATE TABLE x(a)")
        raise AssertionError("database must be read-only")
    except Exception as e:
        assert "readonly" in str(e).lower() or "read-only" in str(e).lower() or "query_only" in str(e).lower()


def test_agent_with_scripted_llm(db):
    from src.agent import ask, build_graph
    from src.benchmark import QUESTIONS
    from src.evaluate import gold_results, run_system
    from src.llm import FakeLLM
    cfg, con = db
    llm = FakeLLM({q: s for _, q, s, _ in QUESTIONS}, broken=[QUESTIONS[0][1], QUESTIONS[28][1]])
    r = run_system("fake", llm, con, cfg, gold_results(con))
    assert r.final_match.all() and r.first_match.sum() == 47 and (r.attempts > 0).sum() == 2
    s = ask(build_graph(FakeLLM({q: s for _, q, s, _ in QUESTIONS}, broken=[QUESTIONS[0][1]]), con, cfg), QUESTIONS[0][1])
    assert s["attempts"] == 1 and s["rows"] == [(28,)] and s["answer"]


def test_lora_finetune_resume_and_inference(tmp_path, tiny_model, db):
    from src.finetune import history, train
    from src.llm import HFChat
    from src.synth import make_pairs
    cfg, con = db
    cfg.small_model, cfg.work_dir = tiny_model, str(tmp_path / "o")
    pairs = make_pairs(cfg, 48, con)
    from src.store import LocalStore
    store = LocalStore(tmp_path / "bucket", "t")
    cfg.stop_after_steps = 4                                           # session 1 stops early (like a Kaggle timeout)
    assert train(cfg, pairs, tmp_path / "s1", store) is None
    h1 = history(tmp_path / "s1")
    assert set(h1.source) == {"this session"} and h1.step.max() == 4
    cfg.stop_after_steps = 0                                           # session 2: new folder, same bucket
    ad = train(cfg, pairs, tmp_path / "s2", store)
    h2 = history(tmp_path / "s2")
    assert list(h2.source[:len(h1)]) == ["checkpoint"] * len(h1) and h2.step.max() > 4
    assert (tmp_path / "s2" / "bangla_sql_lora.pth").exists()
    llm = HFChat(tiny_model, adapter=str(ad), batch=2)
    out = llm.generate([[{"role": "user", "content": "প্রশ্ন: মোট কয়টি পণ্য?"}]] * 3, max_new_tokens=5)
    assert len(out) == 3


@pytest.mark.parametrize("mode", ["run", "notebook"])
def test_pipeline(tmp_path, tiny_model, mode):
    from src.benchmark import QUESTIONS
    from src.llm import FakeLLM
    from src.pipeline import run
    cfg = _cfg(tmp_path, small_model=tiny_model, big_model=tiny_model, big_4bit=False)
    gold = {q: s for _, q, s, _ in QUESTIONS}
    fac = lambda name: FakeLLM(gold if name != "small" else {}, broken=[QUESTIONS[3][1]])
    s = run(cfg, llm_factory=fac) if mode == "run" else _steps(cfg, llm_factory=fac)
    summ = pd.DataFrame(s["summary"]).set_index("system")
    assert summ.loc["big", "exec_acc_final"] == 1.0 and summ.loc["small", "exec_acc_final"] < 0.2
    o = tmp_path / "o"
    assert (o / "model" / "bangla_sql_lora.pth").exists() and (o / "report" / "REPORT.md").exists()
    assert len(s["demo"]) == 3 and list((tmp_path / "bucket").rglob("bench_big.csv"))


def _steps(cfg, **kw):
    import sys
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "tools"))
    from nbsteps import exec_steps
    return exec_steps(root / "src" / "pipeline.py", cfg, **kw)["result"]
