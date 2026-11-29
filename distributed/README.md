# Distributed inference profiles

The default Vast deployments use tensor parallelism on one host. Two 24 GB cards
give 48 GB aggregate VRAM, not a uniform memory pool. Model weights, activations and
KV cache must fit each rank. The large profile needs four 24 GB cards or an adjusted
profile on suitable hardware; never schedule it on the two-card host.

## TP + PP across physical hosts (Ray)

Use two dedicated GPU nodes on the same fast private network, each with two GPUs.
Do not split a single model across Modal and Vast.
A ready-to-render candidate Helm profile is included in pp-values.yaml.
Run from the repository root:

    bash scripts/pp-experiment.sh render

Only after approving the cost of both hosts and verifying the rendered manifest:

    APPROVE_GPU_EXPERIMENT=yes bash scripts/pp-experiment.sh deploy
    kubectl -n inference-pp get pods -o wide

After testing: helm uninstall distributed -n inference-pp, then stop both VMs.
The Ray profile is isolated from the default single-VM controller. Install KubeRay and use the
upstream production-stack chart example:

    helm repo add kuberay https://ray-project.github.io/kuberay-helm/
    helm repo add vllm https://vllm-project.github.io/production-stack
    helm repo update
    helm upgrade --install kuberay-operator kuberay/kuberay-operator -n ray-system --create-namespace
    git clone https://github.com/vllm-project/production-stack.git /tmp/vllm-production-stack
    cp /tmp/vllm-production-stack/tutorials/assets/values-15-a-minimal-pipeline-parallel-example-raycluster.yaml distributed/local-values.yaml

Inspect the actual chart schema, set modelURL to a compatible model, configure
TP=2, PP=2, two GPU per host, runtimeClassName=nvidia and GPU taint tolerations.
Make sure the Ray head/worker use the same image and model revision. Render and
inspect the chart BEFORE installation:

    helm template distributed vllm/vllm-stack -n inference -f distributed/local-values.yaml
    helm upgrade --install distributed vllm/vllm-stack -n inference -f distributed/local-values.yaml

The above is an opt-in upstream integration, not managed by the single-VM
controller. Budget and stop both machines separately. Remove the Helm release
and stop all rented hosts after experiments.

https://docs.vllm.ai/projects/production-stack/en/latest/use_cases/pipeline-parallelism-kuberay.html

## Independent replicas / data-parallel serving

Add another LiteLLM deployment with the same public alias only after setting an
explicit budget for the second provider. The bridge already has distinct
provider-specific routes. This is request-level load balancing, not shared VRAM
or vLLM's expert/data-parallel process group. Never enable cross-provider
automatic fallback by default.

For native DP, use a supported model and the engine version's documented
--data-parallel-size option. The required GPU count is TP * PP * DP. See:
https://docs.vllm.ai/en/latest/serving/data_parallel_deployment/

## llm-d, LMCache, KEDA

These are integration targets, not enabled services. llm-d adds cache-aware
routing and disaggregated serving; LMCache can offload/reuse KV cache; KEDA
scales workloads but cannot by itself create Vast machines. Use the official
examples with a separately approved GPU budget:
https://github.com/llm-d/llm-d
https://github.com/LMCache/LMCache
https://keda.sh/

