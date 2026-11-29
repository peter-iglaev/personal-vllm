#!/usr/bin/env bash
set -euo pipefail
: "${GATEWAY_KEY:?Set key}"
BASE="${BASE_URL:-http://localhost:4000/v1}"
MODEL="${1:-general}"
# First call is free of GPU wake; second is a real inference request.
curl -fsS "$BASE/models" -H "Authorization: Bearer $GATEWAY_KEY"
printf '\n'
python3 -c 'import json,sys; print(json.dumps({"model":sys.argv[1],"messages":[{"role":"user","content":"Write a Python function to check whether a number is prime. Explain briefly."}],"max_tokens":256,"stream":True}))' "$MODEL" |
  curl -fNsS --max-time 1200 "$BASE/chat/completions" -H "Authorization: Bearer $GATEWAY_KEY" -H 'Content-Type: application/json' --data-binary @-

