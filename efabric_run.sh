#!/usr/bin/env bash
# Full run on one 24 GB GPU: search first, then serve an open model and answer the questions.
# Rankings that are already in out/ are reused.
set -eo pipefail
MODEL=${MODEL:-Qwen/Qwen2.5-7B-Instruct}
pip install -q --no-cache-dir -r requirements-gpu.txt
python -m pytest -q
for s in dev test; do [ "$(wc -c < out/ranked_$s.json 2>/dev/null || echo 0)" -gt 100000 ] || python search_eval.py --split $s; done
vllm serve "$MODEL" --port 8000 --max-model-len 24576 --gpu-memory-utilization 0.90 > out/vllm.log 2>&1 &
trap 'kill %1 || true' EXIT
for i in $(seq 1 120); do curl -sf localhost:8000/v1/models >/dev/null && break; sleep 10; done
python answer_eval.py --split dev --limit 20 --model "$MODEL"
for s in dev test; do python answer_eval.py --split $s --model "$MODEL"; done
