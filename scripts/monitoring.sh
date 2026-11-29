#!/usr/bin/env bash
set -euo pipefail
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
helm repo update
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace -f monitoring/values.yaml --wait --timeout 10m
kubectl apply -f monitoring/service-monitor.yaml
# Optional: hardware metrics; verify consumer GPU support before using results.
echo "Grafana: kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80"

