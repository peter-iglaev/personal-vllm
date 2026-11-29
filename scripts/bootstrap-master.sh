#!/usr/bin/env bash
set -euo pipefail
# Run on a dedicated Ubuntu VPS, not over an existing cluster.
command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
IP="$(tailscale ip -4 | head -1)"
test -n "$IP"
if [ -e /etc/rancher/k3s/k3s.yaml ]; then
  echo "Existing K3s installation: refusing to overwrite"; exit 1
fi
curl -sfL https://get.k3s.io | sudo env INSTALL_K3S_EXEC="server --node-ip=$IP --advertise-address=$IP --tls-san=$IP --flannel-iface=tailscale0 --secrets-encryption --disable=traefik" sh -
mkdir -p "$HOME/.kube"
sudo install -m 600 -o "$(id -u)" -g "$(id -g)" /etc/rancher/k3s/k3s.yaml "$HOME/.kube/config"
kubectl label node "$(hostname | tr '[:upper:]' '[:lower:]')" personal-vllm.io/role=control --overwrite
kubectl get nodes -o wide
echo "Master address: $IP. Keep port 6443 and node networking private to the tailnet."

