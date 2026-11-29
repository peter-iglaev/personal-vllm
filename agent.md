# Agent instructions — personal-vllm

## Mission
Build and operate a daily self-hosted alternative to Claude and a practical AI
infrastructure portfolio. Use only vLLM. No external commercial or hosted LLM
inference APIs, no SGLang, no Jupyter, no simulated GPU workloads. Cloud APIs
for provisioning hardware are allowed.

## Architecture and decisions
- Assume zero owned GPUs. Use a session-only loopback gateway on the CPU workstation for Modal. Bring up K3s only for a planned rental lab.
  Start with Modal general for bursty chat and quality-vast for a booked KVM session.
  Keep single-GPU/cache-off/TP2 labs opt-in and run them on rented hardware.
- Open WebUI for web/iPhone, LiteLLM as the unified authenticated API, bridge for
  private Modal authentication and Vast lifecycle/admission.
- Modal: own weights, serverless multi-model and intra-host TP, scale to zero.
- Vast: genuine KVM worker(s), not ordinary Docker pods; dedicated existing VM
  is started/stopped by the controller. Keep weights on its local disk.
- Multiple model profiles from day one; prioritize actual coding and agent
  quality per dollar. Candidate models are not guaranteed Opus equivalents.
- CUDA/PyTorch/NCCL, native vLLM TP, opt-in Ray/KubeRay PP, independent replicas
  for data-parallel serving. Do not shard one model across internet providers.
- Prometheus/Grafana; optional DCGM. llm-d, LMCache, KEDA and automatic GPU provisioning are explicit extensions,
  not falsely claimed as completed. Optional CPU VPS Terraform and PP Helm
  configurations are included but must be validated before use.

## Spending / security
Budget: USD 20 total personal funds/month including the CPU host, disk, traffic and tax, separate Modal credits if available.
Never rent, create, restart or deploy paid GPU resources without explicit user
approval. Never assume credits, GPU prices or availability. A local conservative
reservation ledger is not a billing cap. Confirm provider-native limits and
balances before enabling automatic GPU starts. No automatic fallback to a
paid backend by default. Keep max one Vast lease, cap runtime, stop on idle,
reconcile billing, and verify stop in provider console. Disks may still bill.
No credentials, private hostnames, tokens or customer data in this public repo.
Do not print secrets, expose Kubernetes API, Ray, raw vLLM or model weights to
the public Internet. Use private network and authenticate clients. Review
dependencies and immutable digests. Do not run commands against employer data.

## Working protocol
1. Inspect existing files and status. Read upstream official docs and model card.
2. Make the smallest coherent change; retain multi-model/provider design.
3. Run make validate and add tests for behavior changes. For real GPU tests,
   obtain approval, record hardware, model revision, quantization, engine tag,
   context, TTFT/TPOT, token throughput and cost, and verify resource teardown.
4. Never fabricate performance, benchmark results, prices, successful deployment,
   or test execution. Distinguish structural checks from actual GPU execution.
5. Open a reviewable PR, update English README and this file for durable
   decisions. Do not merge or deploy without explicit approval.
6. Current blocking work: live validation of all GPU profiles and tool parsers,
   Modal proxy redirect/streaming, Vast CLI auth/stop behavior, provider billing
   limits, independent watchdog, PP example, and immutable dependency pinning.

The requested outcome is a working system, not a months-long roadmap. Prioritize
end-to-end functionality and protect the budget.


Keep request validation ahead of GPU admission and keep Modal proxy credentials
within the configured HTTPS origin when polling for results.
