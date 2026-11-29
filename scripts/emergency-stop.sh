#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
# Disable admission before scaling and stopping. Modal stop affects both deployments.
kubectl -n inference scale deployment/bridge --replicas=0 || true
kubectl -n inference scale deployment/quality-vast deployment/coding-vast deployment/fast-vast deployment/large-vast --replicas=0 || true
if [[ -n "${VAST_INSTANCE_ID:-}" ]]; then
  vastai stop instance "$VAST_INSTANCE_ID" --api-key "$VAST_API_KEY"
fi
echo "Confirm Vast is stopped in console; storage may still be billed."
echo "To stop Modal too: modal app stop personal-vllm"

