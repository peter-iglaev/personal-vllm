#!/usr/bin/env bash
set -euo pipefail
kubectl get runtimeclass nvidia
helm repo add nvdp https://nvidia.github.io/k8s-device-plugin --force-update
helm repo update
helm upgrade --install nvidia-device-plugin nvdp/nvidia-device-plugin -n gpu-system --create-namespace -f k8s/device-plugin-values.yaml
kubectl get nodes -o custom-columns='NAME:.metadata.name,GPU:.status.allocatable.nvidia\.com/gpu'

