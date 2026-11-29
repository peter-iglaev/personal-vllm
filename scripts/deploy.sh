#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
test -f .env
set -a
source .env
set +a
: "${GATEWAY_KEY:?Generate a key first}"
: "${BRIDGE_KEY:?Generate a different key first}"
: "${WEBUI_SECRET_KEY:?Generate a key first}"
: "${VLLM_IMAGE:?Set image}"
: "${LITELLM_IMAGE:?Set image}"
: "${WEBUI_IMAGE:?Set image}"
command -v envsubst >/dev/null
kubectl apply -f k8s/base.yaml
kubectl -n inference create secret generic platform-secrets --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f -
kubectl -n inference create configmap bridge-code --from-file=controller/bridge.py --from-file=controller/requirements.txt --dry-run=client -o yaml | kubectl apply -f -
kubectl -n inference create configmap profiles --from-file=models/profiles.json --dry-run=client -o yaml | kubectl apply -f -
kubectl -n inference create configmap gateway-config --from-file=gateway/config.yaml --dry-run=client -o yaml | kubectl apply -f -
# Do not reapply zero replica manifests over an active managed GPU lease.
for p in quality-vast coding-vast fast-vast large-vast; do
  if kubectl -n inference get deployment "$p" >/dev/null 2>&1; then
    test "$(kubectl -n inference get deployment "$p" -o jsonpath='{.spec.replicas}')" = 0 || { echo "Stop GPU lease before redeploy"; exit 1; }
  fi
  envsubst '$VLLM_IMAGE' < "k8s/$p.yaml" | kubectl apply -f -
done
envsubst '$LITELLM_IMAGE $WEBUI_IMAGE' < k8s/control.yaml | kubectl apply -f -
kubectl -n inference rollout restart deployment/bridge deployment/litellm deployment/webui
kubectl -n inference rollout status deployment/bridge --timeout=600s
kubectl -n inference rollout status deployment/litellm --timeout=600s
kubectl -n inference rollout status deployment/webui --timeout=600s

