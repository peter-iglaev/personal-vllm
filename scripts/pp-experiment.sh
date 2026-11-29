#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
helm repo add kuberay https://ray-project.github.io/kuberay-helm/ --force-update
helm repo add vllm https://vllm-project.github.io/production-stack --force-update
helm repo update
if [[ "${1:-render}" == render ]]; then
  helm template distributed vllm/vllm-stack --namespace inference-pp -f distributed/pp-values.yaml
  exit 0
fi
if [[ "${1:-}" != deploy || "${APPROVE_GPU_EXPERIMENT:-}" != yes ]]; then
  echo "Render first; use APPROVE_GPU_EXPERIMENT=yes bash scripts/pp-experiment.sh deploy only after approving two GPU VM leases."
  exit 1
fi
# This does not rent or start hosts. Confirm they are in the same private network.
kubectl get nodes -l personal-vllm.io/role=gpu -o wide
helm upgrade --install kuberay-operator kuberay/kuberay-operator -n ray-system --create-namespace --wait --timeout 5m
helm upgrade --install distributed vllm/vllm-stack -n inference-pp --create-namespace -f distributed/pp-values.yaml
kubectl -n inference-pp get pods -o wide
echo "Verify the Ray head and worker are on distinct hosts. Uninstall the release and stop both VMs after testing."
