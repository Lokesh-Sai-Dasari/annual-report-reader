#!/usr/bin/env bash
# Full run on one 24 GB GPU: search first, then serve an open model and answer the questions.
set -eo pipefail
MODEL=${MODEL:-Qwen/Qwen2.5-7B-Instruct}
pip install -q --no-cache-dir -r requirements-gpu.txt
python -m pytest -q
python search_eval.py --smoke
for s in dev test; do python search_eval.py --split $s; done
vllm serve "$MODEL" --port 8000 --max-model-len 24576 --gpu-memory-utilization 0.90 > out/vllm.log 2>&1 &
for i in $(seq 1 120); do curl -sf localhost:8000/v1/models >/dev/null && break; sleep 10; done
python answer_eval.py --split dev --limit 20
for s in dev test; do python answer_eval.py --split $s --model "$MODEL"; done
kill %1 || true
