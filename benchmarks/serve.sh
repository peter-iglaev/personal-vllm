#!/usr/bin/env bash
set -euo pipefail
: "${MODEL:?Set served alias}"
: "${TOKENIZER:?Set model tokenizer ID}"
# Direct vLLM port-forward. Do not run without a bounded GPU lease.
vllm bench serve --backend openai-chat --base-url "${BASE_URL:-http://127.0.0.1:8000}" --endpoint /v1/chat/completions --model "$MODEL" --tokenizer "$TOKENIZER" --dataset-name random --random-input-len 1024 --random-output-len 256 --num-prompts 20 --request-rate 2

