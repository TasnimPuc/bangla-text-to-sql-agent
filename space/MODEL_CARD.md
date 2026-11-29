---
base_model: Qwen/Qwen2.5-Coder-1.5B-Instruct
library_name: peft
tags: [text-to-sql, bangla, bengali, lora, sqlite, langgraph]
license: apache-2.0
language: [bn]
---
# Bangla Text-to-SQL LoRA (Qwen2.5-Coder-1.5B-Instruct)

LoRA adapter trained on synthetic Bangla question → SQLite pairs for a super-shop schema, used inside a LangGraph
agent (generate → check/execute read-only → repair → answer in Bangla). The training prompt is the agent's prompt
(`src/agent.py::sql_messages`), so use the adapter through the agent code in the GitHub repo.

- Files: PEFT adapter folder + `bangla_sql_lora.pth` (raw adapter state dict + metadata).
- Benchmark (49 hand-written Bangla questions, execution accuracy vs zero-shot 1.5B and 7B): `results/REPORT.md`.
- Trained for one demo schema; on another database give the agent its schema text (the app does this for uploads).
