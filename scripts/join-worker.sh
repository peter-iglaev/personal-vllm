#!/usr/bin/env bash
set -euo pipefail
: "${MASTER_IP:?Set master tailnet IPv4}"
: "${K3S_TOKEN:?Set agent join token securely}"
nvidia-smi
nvidia-smi topo -m
command -v nvidia-container-runtime >/dev/null || { echo "Install NVIDIA Container Toolkit first"; exit 1; }
command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
IP="$(tailscale ip -4 | head -1)"
curl -sfL https://get.k3s.io | sudo env K3S_URL="https://$MASTER_IP:6443" K3S_TOKEN="$K3S_TOKEN" INSTALL_K3S_EXEC="agent --node-ip=$IP --flannel-iface=tailscale0 --node-label=nvidia.com/gpu.present=true --node-label=personal-vllm.io/role=gpu --node-label=personal-vllm.io/provider=vast --node-taint=dedicated=gpu:NoSchedule" sh -
sudo mkdir -p /opt/personal-vllm/models

