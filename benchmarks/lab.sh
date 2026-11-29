#!/usr/bin/env bash
# Run from the repo root against an already running lab.
set -euo pipefail
concurrency="${1:-1}"
[[ "$concurrency" =~ ^[1-9][0-9]*$ ]] || { echo "Expected a positive concurrency" >&2; exit 2; }
k=(kubectl -n inference)
"${k[@]}" rollout status deployment/personal-llm --timeout=10m
pod="$("${k[@]}" get pods -l app=personal-llm --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')"
mkdir -p results
run="$(mktemp -d results/lab-XXXXXXXX)"
remote="/tmp/${run##*/}.json"
"${k[@]}" get pod "$pod" -o yaml > "$run/pod.yaml"
"${k[@]}" exec "$pod" -- nvidia-smi -L > "$run/gpus.txt"
metrics=(python3 -c 'from urllib.request import urlopen; print(urlopen("http://127.0.0.1:8000/metrics", timeout=10).read().decode())')
"${k[@]}" exec "$pod" -- "${metrics[@]}" > "$run/before.prom"
"${k[@]}" exec "$pod" -- sh -c 'export OPENAI_API_KEY="$VLLM_API_KEY"; exec vllm bench serve "$@"' sh \
  --base-url http://127.0.0.1:8000 --backend openai --endpoint /v1/completions \
  --model personal --tokenizer /model \
  --dataset-name prefix_repetition --seed 42 --num-prompts 64 \
  --prefix-repetition-num-prefixes 4 --prefix-repetition-prefix-len 1024 \
  --prefix-repetition-suffix-len 64 --prefix-repetition-output-len 128 \
  --max-concurrency "$concurrency" --ignore-eos --percentile-metrics ttft,tpot,e2el \
  --metric-percentiles 50,95 --save-result --result-filename "$remote"
"${k[@]}" exec "$pod" -- cat "$remote" > "$run/bench.json"
"${k[@]}" exec "$pod" -- rm -f "$remote"
"${k[@]}" exec "$pod" -- "${metrics[@]}" > "$run/after.prom"
python3 - "$run/bench.json" <<'PY'
import json
import sys

with open(sys.argv[1]) as source:
    result = json.load(source)
if result["completed"] != 64:
    sys.exit(f"Only {result['completed']} of 64 requests completed")
PY
echo "Saved results to $run"
