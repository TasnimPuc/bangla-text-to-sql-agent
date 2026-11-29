from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Config:
    seed: int = 42
    today: str = "2026-11-29"             # reference "today" for relative dates (গত মাসে, এই বছর ...)

    # --- demo database: a Bangladeshi super-shop chain (SQLite, generated deterministically) ---
    start_date: str = "2024-01-01"
    n_customers: int = 4000
    orders_per_day: int = 70

    # --- synthetic training pairs (Bangla templates x slot values) for LoRA fine-tuning ---
    n_train_pairs: int = 6000

    # --- models ---
    small_model: str = "Qwen/Qwen2.5-Coder-1.5B-Instruct"   # zero-shot and LoRA fine-tuned
    big_model: str = "Qwen/Qwen2.5-Coder-7B-Instruct"       # zero-shot baseline, 4-bit
    big_4bit: bool = True
    evaluate_models: tuple = ("small", "small+lora", "big")  # which systems to run on the benchmark

    # --- LoRA fine-tuning (resumable) ---
    lora_r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    epochs: int = 1
    batch_size: int = 8
    grad_accum: int = 1
    lr: float = 2e-4
    max_len: int = 1024
    ckpt_every: int = 100                 # optimizer steps between bucket checkpoints
    stop_after_steps: int = 0             # >0: pause after this many steps in one session (Kaggle time budget)

    # --- agent ---
    max_repairs: int = 2
    max_rows: int = 50
    gen_batch: int = 8
    max_new_tokens_sql: int = 256
    max_new_tokens_answer: int = 160

    # --- outputs ---
    work_dir: str = "/kaggle/working/text2sql"
    hub_model_repo: str = ""              # e.g. "your-hf-user/qwen2.5-coder-1.5b-bangla-sql-lora" (needs HF_TOKEN)
    hub_space_repo: str = ""              # e.g. "your-hf-user/bangla-text-to-sql"   (Streamlit, Docker Space)
    hf_token_secret: str = "HF_TOKEN"

    # --- checkpoints in your GCS bucket -> resume after a crash ---
    project_id: str = ""
    bucket: str = ""
    bucket_location: str = "US"
    gcs_prefix: str = "bangla-text2sql"
    run_name: str = "main"
    local_store: str = ""

    def to_dict(self):
        return asdict(self)
