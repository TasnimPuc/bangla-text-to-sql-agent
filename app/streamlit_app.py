"""Streamlit: ask the demo shop database (or your own SQLite file) questions in Bangla.

    MODEL_ID=your-hf-user/qwen2.5-coder-1.5b-bangla-sql-lora streamlit run app/streamlit_app.py
    # or an OpenAI-compatible API: OPENAI_BASE_URL=... OPENAI_API_KEY=... OPENAI_MODEL=... streamlit run app/streamlit_app.py
"""
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

for p in (Path(__file__).resolve().parent, Path(__file__).resolve().parents[1]):
    sys.path.insert(0, str(p))

import pandas as pd
import streamlit as st

from src import shopdb, sqltools
from src.agent import ask, build_graph
from src.config import Config

MODEL_ID = os.environ.get("MODEL_ID", "model/adapter")
BASE = os.environ.get("BASE_MODEL", "Qwen/Qwen2.5-Coder-1.5B-Instruct")
st.set_page_config(page_title="বাংলা Text-to-SQL", page_icon="🗄️", layout="wide")


@st.cache_resource
def llm():
    if os.environ.get("OPENAI_API_KEY"):
        from src.llm import OpenAIChat
        return OpenAIChat()
    from src.llm import HFChat
    adapter = MODEL_ID
    if not os.path.exists(adapter):
        from huggingface_hub import snapshot_download
        adapter = snapshot_download(MODEL_ID)
    return HFChat(BASE, adapter=adapter, batch=1)


@st.cache_resource
def demo_db():
    cfg = Config(today=date.today().isoformat())
    return str(shopdb.build(Path(tempfile.gettempdir()) / f"shop_{cfg.today}.db", cfg)), cfg


st.title("🗄️ বাংলায় প্রশ্ন করো, ডেটাবেস উত্তর দেবে")
db_path, cfg = demo_db()
schema = shopdb.SCHEMA_TEXT
up = st.sidebar.file_uploader("নিজের SQLite ফাইল (ঐচ্ছিক)", type=["db", "sqlite", "sqlite3"])
if up is not None:
    f = Path(tempfile.gettempdir()) / "user.db"
    f.write_bytes(up.read())
    db_path = str(f)
    from src.schema import describe
    schema = describe(sqltools.connect_ro(db_path))
st.sidebar.markdown(f"**আজ:** {cfg.today}\n\n**স্কিমা**")
st.sidebar.code(schema, language="text")
con = sqltools.connect_ro(db_path)
graph = build_graph(llm(), con, cfg, today=cfg.today, schema=schema)
examples = ["গত মাসে সবচেয়ে বেশি বিক্রি কোনটা?", "চট্টগ্রামের শাখাগুলোর এ বছরের মোট বিক্রি কত?",
            "বিকাশে পেমেন্ট করা অর্ডারের গড় মূল্য কত?", "কোন জেলার গ্রাহক সবচেয়ে বেশি?"]
q = st.selectbox("উদাহরণ", [""] + examples)
q = st.text_input("প্রশ্ন", q)
if q:
    with st.spinner("SQL লেখা ও চালানো হচ্ছে..."):
        s = ask(graph, q)
    st.success(s["answer"])
    st.code(s["sql"], language="sql")
    if s.get("rows"):
        st.dataframe(pd.DataFrame(s["rows"], columns=s["columns"]), use_container_width=True, hide_index=True)
    st.caption(f"repair: {s['attempts']} বার · {s['seconds']:.1f} s · শুধু read-only SELECT চালানো হয়")
