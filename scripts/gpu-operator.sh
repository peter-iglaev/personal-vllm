#!/usr/bin/env bash
set -euo pipefail
# Explicit alternate deployment. Do not run alongside the standalone device plugin.
if helm status nvidia-device-plugin -n gpu-system >/dev/null 2>&1; then
  echo "Remove the standalone device plugin first (during maintenance)."; exit 1
fi
helm repo add nvidia https://helm.ngc.nvidia.com/nvidia --force-update
helm repo update
helm upgrade --install gpu-operator nvidia/gpu-operator -n gpu-system --create-namespace -f k8s/gpu-operator-values.yaml

