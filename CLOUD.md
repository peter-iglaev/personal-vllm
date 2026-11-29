# Personal vLLM Cloud

Self-hosted, multi-model and multi-provider LLM inference for daily use and
hands-on AI infrastructure engineering. One engine: **vLLM**. No external
LLM inference providers. Target personal spend: USD 20/month including fixed costs, plus any
verified free Modal credits. No notebooks or simulated GPUs.

## Architecture

```mermaid
flowchart TD
  C[Web / iPhone / IDE / Hermes] --> W[Open WebUI]
  C --> G[LiteLLM]
  W --> G
  subgraph VPS[Persistent CPU VPS / K3s]
    W
    G --> B[Private bridge + admission ledger]
    P[Prometheus / Grafana]
  end
  B --> M[Modal serverless: vLLM]
  B --> V[Vast KVM GPU worker: vLLM]
  M --> M1[General: one GPU]
  M --> M2[Coding: two GPUs, TP2]
  V --> V0[Quality: one RTX 5090]
  V --> V1[Coding or fast: two GPUs, TP2]
  V --> V2[Large: four GPUs, TP4]
  B -. start / stop dedicated VM .-> V
  P -. scrape running Kubernetes vLLM .-> V
```

Modal runs our vLLM, but is not a K3s worker. Vast KVM workers are actual K3s
nodes. Ray/PP experiments stay within a fast private network at one provider.
Independent replicas may be balanced across clouds; never assume shared VRAM.

## Status and limitations

This repository contains deployable configuration and scripts, not a verified
live deployment. No paid instances have been started by adding these files.
Model/GPU compatibility, tool parsers, image availability and version
compatibility require real smoke tests. The 120B profile needs more than 48 GB;
it is opt-in. The bridge does not provision a fresh Vast VM: it wakes and stops
a manually selected dedicated KVM instance. Stop is not destroy. Persistent
disk fees, startup delays, taxes and provider interruptions may apply. The
reservation ledger conservatively limits admissions, not actual invoices.
Set provider-native limits separately. A provider-side emergency stop is
required if the VPS/controller is down.

## Profiles

| Gateway alias | Weights | Compute | TP / PP |
| --- | --- | --- | --- |
| general | Qwen3.8-27B AWQ | Modal L40S | 1 / 1 |
| coding | Nanbeige4.3-33B INT4 | Modal 2 A10 | 2 / 1 |
| quality-vast | same Qwen3.8-27B AWQ | Vast RTX 5090 32 GB | 1 / 1 |
| coding-vast | same Nanbeige | Vast 2 RTX 3090 | 2 / 1 |
| fast-vast | Qwen3.6-35B-A3B AWQ | Vast 2 RTX 3090 | 2 / 1 |
| large-vast | GPT-OSS 120B MXFP4 | dedicated 4-GPU 96 GB host | 4 / 1 |

Model card recommendations are not verified launch results. See
[profiles](models/profiles.json). Only one Vast model is active at a time.
The controller rejects conflicting requests and profiles exceeding VAST_GPU_COUNT.
Set the actual physical GPU count before enabling auto-wake. Adjust the profile and deployment together.

## 1. Local prerequisites

On an admin workstation: Git, Python 3.12+, kubectl, Helm, curl, openssl and
gettext/envsubst. Use Ubuntu for the VPS and GPU VM. Run commands from repo root.

    git clone https://github.com/peter-iglaev/personal-vllm.git
    cd personal-vllm
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements-dev.txt vastai
    cp .env.example .env
    chmod 600 .env
    openssl rand -hex 32
    openssl rand -hex 32
    openssl rand -hex 32
    make validate

Put the three independent values into GATEWAY_KEY, BRIDGE_KEY and
WEBUI_SECRET_KEY. Never paste keys into Git or shared chat. Review the image
tags and resolve immutable digests before a long-lived deployment.
make validate checks Python syntax, YAML structure, profile consistency and
shell syntax; it does not launch models.

## 2. CPU control plane

If no suitable VPS exists, an optional [Hetzner Terraform module](infra/terraform/README.md) is provided. Do not apply it until costs and the plan are approved.

On a dedicated VPS, clone this repo, install Helm/gettext, then run:

    bash scripts/bootstrap-master.sh
    kubectl get nodes -o wide

This installs Tailscale, K3s, a private node IP and labels the CPU node.
If K3s already exists, do not reinstall it: use its kubeconfig and label the
appropriate CPU node personal-vllm.io/role=control. Restrict the API and all
K3s node ports to the tailnet; allow node-to-node Flannel VXLAN UDP 8472 and
required K3s ports only inside that trusted network. Ensure the tailnet ACL
allows peer connections. Check disk space for images, logs and WebUI history.
K3s docs: https://docs.k3s.io/installation/requirements
Network: https://docs.k3s.io/networking/distributed-multicloud

## 3. Modal: two private model deployments

Register at https://modal.com, verify the actual credit allowance and set a
workspace spending limit before deployment. No assumed promotional credits.

    modal setup
    make modal
    modal app list
    modal app logs personal-vllm

The two web functions start vLLM with their own model, GPU count and TP
configuration. min_containers=0 / max_containers=1, idle window 60 seconds.
Separate persistent volumes cache weights and compiled kernels. Deployment
does not constitute successful inference. Set the HTTPS URLs printed by
Modal and workspace proxy token in .env. URLs must be official modal.run or
modal.direct endpoints. See https://modal.com/docs/sdk/py/latest/web_server.

## 4. Vast: real GPU worker

Use a dedicated VM and verify KVM support, hourly TOTAL (not per GPU), disk
fees, GPU count, reliability, network and RAM. For discovery only:

    set -a; source .env; set +a
    bash scripts/vast-search.sh

In the Vast console choose a suitable Ubuntu KVM offer, not a Docker
container. Start it only after approval. On that GPU host, install compatible
NVIDIA driver and NVIDIA Container Toolkit according to the vendor:
https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html

    nvidia-smi
    nvidia-smi topo -m

On master, privately obtain the join token:

    sudo cat /var/lib/rancher/k3s/server/node-token

On GPU VM, export MASTER_IP (master Tailscale IPv4) and K3S_TOKEN securely,
clone the repo and run:

    bash scripts/join-worker.sh

On master:

    kubectl get nodes -o wide
    # On previously joined workers, label the verified GPU node nvidia.com/gpu.present=true.
    make gpu-plugin
    kubectl get nodes -o custom-columns='NAME:.metadata.name,GPU:.status.allocatable.nvidia\.com/gpu'

This makes physical GPUs visible to Kubernetes. The default is the minimal
Device Plugin for preinstalled drivers/toolkit. The optional
scripts/gpu-operator.sh is an alternative, not a second plugin. See
https://docs.k3s.io/advanced and https://github.com/NVIDIA/k8s-device-plugin.

Stop the dedicated VM from the provider console once joining is verified.
Enter its numeric instance ID, actual hourly all-in compute rate and Vast
API key in .env on the CPU host. Keep VAST_AUTOSTART=false until manual
start/stop verification and budget review; then set it true and redeploy.

## 5. Deploy the CPU services and dormant GPU workloads

Copy the filled .env to the VPS securely, not through Git.

    make deploy
    kubectl -n inference get pods,svc,pvc
    kubectl -n inference get deployments

This creates namespaces, secrets, ConfigMaps, persistent volumes, limited
RBAC, CPU services and zero-replica GPU Deployments. The bridge handles
private Modal proxy headers, static model discovery without GPU wake,
streaming and Vast lifecycle. LiteLLM exposes all model aliases. No
automatic fallback is enabled; model discovery does not trigger inference.

For initial setup use a private port-forward on the VPS or SSH tunnel:

    kubectl -n inference port-forward svc/webui 8080:8080
    kubectl -n inference port-forward svc/litellm 4000:4000

Run separate terminals. Register the first WebUI admin privately. Change
ENABLE_SIGNUP to false in k8s/control.yaml, then redeploy before exposing
to other devices. Use Tailscale Serve with a persistent local port-forward
or a private ingress. Never enable Funnel or expose unauthenticated endpoints.

    sudo tailscale serve --bg http://127.0.0.1:8080

Open the tailnet HTTPS URL in Safari or a compatible mobile client. On IDE/
Hermes use the authenticated LiteLLM URL, not the raw vLLM endpoint. An
OpenAI-compatible wire protocol is not a call to OpenAI's inference service.

## 6. First real requests (incur GPU usage)

Only after budget settings and credentials are verified:

    set -a; source .env; set +a
    bash benchmarks/smoke.sh general
    bash benchmarks/smoke.sh coding

Inspect first-token latency, response, actual provider costs and idle shutdown.
The Vast profiles are available after the dedicated worker has been prepared,
stopped and auto-wake enabled:

    bash benchmarks/smoke.sh quality-vast

Chat requests accept one completion and an integer output limit from 1 to 4096.
The bridge prefers `max_completion_tokens` when set, then `max_tokens`, and
defaults to 4096 when both are omitted or null. Invalid JSON and invalid limits
return HTTP 400 before a cost reservation or GPU wake. Modal result redirects
use GET and must stay on the original HTTPS host and port.

On first request the bridge reserves a bounded lease, starts the selected
VM, scales the chosen deployment and waits for readiness. It streams vLLM's
response. The idle watchdog scales down and stops the VM, or forcibly ends
the session on lease expiry. A failed stop is retried. A restart attempts
cleanup of the persisted lease. Keep the controller online and independently
verify provider state. Never bypass it for normal use.

## 7. Parallelism and advanced serving

- TP: optional two GPUs on one machine, each holding weight shards. Check
  topology and NCCL transport, avoid PCIe bottlenecks.
- PP: split transformer layers between hosts using Ray/KubeRay. An opt-in
  [two-host Helm profile](distributed/pp-values.yaml) and render/deploy script
  are included; see [distributed](distributed/README.md).
- DP: independent model replicas and request balancing. The optional
  [gateway example](distributed/gateway-replica-example.yaml) demonstrates
  same-model routes. Native vLLM DP is a separate supported-model experiment.
- Prefix caching enabled. llm-d/LMCache/KEDA integrations are not yet installed.
- Model configurations must be updated together with resource requests; no
  automatic conversion from model size to guaranteed fit.

## 8. Monitoring and quality

    make monitor
    kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80

The ServiceMonitor scrapes live Vast vLLM pods without waking stopped GPUs.
For GPU metrics on supported hardware, install DCGM exporter separately:

    helm repo add nvidia-dcgm https://nvidia.github.io/dcgm-exporter/helm-charts
    helm upgrade --install dcgm nvidia-dcgm/dcgm-exporter -n monitoring -f monitoring/dcgm-values.yaml

Check chart schema and RTX metric support. Modal metrics remain in its
dashboard; never scrape dormant Modal HTTP endpoints. For performance,
port-forward the already running vLLM service (only during approved lease)
and run benchmarks/serve.sh from a vLLM-compatible environment. Evaluate
benchmarks/tasks.jsonl against actual outputs, recording model revision,
quantization, hardware, TP/PP/DP, context length, TTFT, TPOT, p95/p99 and
cost. Do not claim Opus parity from model card scores.

## 9. Budget and teardown

The bridge enforces per-provider estimates and a shared MONTHLY_COMPUTE_LIMIT in the same ledger. Configure actual workspace limits and
prepaid balance where possible. The bridge reserves pessimistically per Modal request and per Vast lease.
Completed Modal requests settle to measured wall time plus a two-minute buffer;
failed requests retain the full reservation. Vast reservations are not refunded.
These estimates can overcount concurrency and persist on disk. It may refuse requests before actual credits run out.
The settings are an admission limit, not a provider hard cap. Adjust only
after reconciling the actual invoice. Storage and taxes are outside estimates.
No automatic cross-provider fallback by default.

    make stop
    modal app stop personal-vllm

The stop target disables the bridge, scales down workloads and stops the
dedicated Vast VM. Verify stopped state and charges in both provider consoles.
Destroy a Vast instance only with explicit approval (discards local weights).
Delete unused Modal volumes only if their contents are disposable. Back up
WebUI and ledger PVCs before deleting the Kubernetes namespace.

## References

- https://docs.vllm.ai/en/stable/serving/parallelism_scaling/
- https://docs.vllm.ai/en/latest/serving/data_parallel_deployment/
- https://modal.com/blog/how-to-deploy-vllm
- https://docs.vast.ai/
- https://docs.litellm.ai/docs/routing
- https://docs.openwebui.com/reference/env-configuration/
- https://huggingface.co/Nanbeige/Nanbeige4.3-33B-INT4
- https://huggingface.co/cyankiwi/Qwen3.8-27B-AWQ-INT4

Read [agent.md](agent.md) for project decisions and mandatory safety rules.
