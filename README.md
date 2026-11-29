# Personal vLLM cluster

Run your own chat model on a private K3s cluster. Start with one Linux machine
as both control plane and GPU worker. Chat clients connect through an
authenticated Kubernetes port-forward to vLLM. Weights and prompts stay on
the worker during inference. The setup downloads a public model and a container
image once. It needs no inference subscription, provider account or cloud controller.

```
terminal / IDE  →  localhost:8000  →  kubectl port-forward  →  vLLM  →  GPU
                                                              ↑
                                                   local read-only weights
```

The base serves Qwen3-4B-Instruct-2507 in FP16 with a 4096-token context,
continuous batching and automatic prefix caching. This small instruction model
leaves room to study serving overhead and test Russian chat or coding prompts.
Assess answer quality on your own tasks before choosing a larger daily model.
The optional [cloud architecture](CLOUD.md) covers the separate Modal/Vast,
WebUI and gateway setup. All commands below use only the private lab.

## Hardware and cost

Use an available NVIDIA card first. A starting **estimate** is an Ampere or newer
GPU with 16 GB VRAM, 32 GB system RAM and SSD space for weights, a large CUDA
image and temporary files. The 4B FP16 weights alone occupy roughly 8 GB;
activations, CUDA graphs and the KV cache need extra space. Check available
VRAM and engine startup logs on the actual card. The image uses CUDA 13;
check driver compatibility before fetching it. For smaller cards, stage a
smaller supported instruction model in the same directory and record its revision.

An owned GPU's incremental energy cost is measured wall power in kW × running
hours × local electricity price. Include idle hours for a machine left on.
Without a GPU, keep the CPU control plane on existing hardware and attach a
manually rented Linux GPU VM for a bounded session over a private network.
For a monthly target of USD 20–30, available GPU hours equal
(budget minus VPS, disk and other fixed charges) / the quoted whole-host hourly
rate. For example, a $25 budget with $5 of fixed costs and a hypothetical
$0.50/hour whole-host rate allows 40 hours before tax. Check the quote for both
cards before a TP2 session. A second GPU is
only needed for that experiment. Scaling a Kubernetes Deployment to zero
releases the GPU allocation; stop the rented VM separately and verify billing.

## Bring up one node

1. Use a private Linux K3s cluster with kubectl, Helm, an NVIDIA driver and
   NVIDIA Container Toolkit on the GPU node. For a new dedicated single machine,
   install the driver and toolkit first, then bootstrap K3s using the private
   network procedure in [the control-plane guide](CLOUD.md#2-cpu-control-plane).
   K3s discovers the NVIDIA runtime on startup. Verify the active kubeconfig
   points to your cluster. The lab uses label `personal-vllm.io/lab=true` for
   scheduling. On the **single machine**, keep the control role so the optional
   monitoring stack can also run there. With separate nodes, use the same lab
   label on the GPU worker and keep the control role on the CPU node.

   ```bash
   nvidia-smi
   kubectl config current-context
   kubectl get nodes
   kubectl get runtimeclass nvidia
   NODE=your-gpu-node  # replace with the Kubernetes node name
   kubectl label node "$NODE" personal-vllm.io/lab=true nvidia.com/gpu.present=true --overwrite
   helm repo add nvdp https://nvidia.github.io/k8s-device-plugin --force-update
   helm repo update nvdp
   # For a cluster without an existing device plugin or GPU Operator
   helm upgrade --install lab-device-plugin nvdp/nvidia-device-plugin -n gpu-system \
     --create-namespace -f lab/device-plugin-values.yaml
   kubectl get node "$NODE" -o 'jsonpath={.status.allocatable.nvidia\.com/gpu}{"\n"}'
   ```

   Continue once the node advertises at least one GPU. See the
   [K3s runtime instructions](https://docs.k3s.io/advanced#nvidia-container-runtime-support).

2. On the **GPU node**, use the Hugging Face CLI to stage a complete, pinned
   snapshot. Keep this directory dedicated to one revision and readable by the
   container. For multiple eligible nodes, stage the same files on each.

   ```bash
   sudo install -d -o "$(id -u)" /opt/personal-vllm/models/personal
   hf download Qwen/Qwen3-4B-Instruct-2507 \
     --revision cdbee75f17c01a7cc42f958dc650907174af0554 \
     --local-dir /opt/personal-vllm/models/personal
   ```

   [Model card](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)

3. Create the namespace and a private key once. From the repository root,
   deploy the base profile, then open a loopback-only port-forward. The
   Service has no external address. The ingress policy allows scraping from
   the monitoring namespace on a cluster enforcing NetworkPolicy.

   ```bash
   kubectl create namespace inference --dry-run=client -o yaml | kubectl apply -f -
   openssl rand -hex 32 | tr -d '\n' | kubectl -n inference create secret generic personal-llm-auth --from-file=token=/dev/stdin
   kubectl apply -k lab/single
   kubectl -n inference rollout status deploy/personal-llm --timeout=15m
   kubectl -n inference port-forward svc/personal-llm 8000:8000
   ```

4. In another shell, send a chat request. IDEs with OpenAI-compatible clients
   can use the same local base URL `http://127.0.0.1:8000/v1`, key and model
   name `personal`.

   ```bash
   KEY="$(kubectl -n inference get secret personal-llm-auth -o jsonpath='{.data.token}' | base64 -d)"
   curl --fail-with-body http://127.0.0.1:8000/v1/chat/completions \
     -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
     -d '{"model":"personal","messages":[{"role":"user","content":"Почему KV-кэш занимает память?"}],"max_tokens":256}'
   ```

## Experiments for an inference engineering portfolio

GoodData's Sr. Inference Engineer role calls for Kubernetes, batching, prefix
caching, parallelism and measurements of latency, throughput per GPU and cost
per answer. Use this sequence to produce a reproducible comparison.
[Job description](https://jobs.ashbyhq.com/gooddata/bd37f7fc-4a58-4661-babd-62ac60fdf8e2)

| Compare | Keep fixed | Question |
| --- | --- | --- |
| `lab/cache-off` vs `lab/single`, concurrency 1 | Same 4 long prefixes, 64 requests, same seed and output length | Does reusing prefill reduce p95 time to first token (TTFT)? |
| `lab/single`, concurrency 1 vs 8 | Same GPU, cache policy and input trace | Where does batching improve output tokens/s at the cost of per-request latency? |
| `lab/single` vs `lab/tp2`, concurrency 8 | Same model and same two-card host, compare one allocated GPU to two | Does sharding each layer across both GPUs beat the cost of collectives for this small model? |

For each trial apply one profile, start with a fresh engine to clear its in-memory
KV cache, and keep the server free of other traffic. The weights survive restarts.
For TP2, inspect `nvidia-smi topo -m` and ensure *one node* advertises two
compatible GPUs. A two-card request stays Pending if the cards are on separate nodes.

```bash
kubectl apply -k lab/single       # or lab/cache-off or lab/tp2
kubectl -n inference rollout restart deployment/personal-llm
bash benchmarks/lab.sh 1         # or 8
```

The script runs the image's own benchmark client in the serving pod, uses the
local tokenizer, and saves JSON plus before/after Prometheus counters, GPU IDs
and the pod spec under `results/`. The client shares host CPU with the server;
keep that placement constant. Inspect p95 TTFT, time per output token (TPOT),
end-to-end latency, completed requests and output tokens/s divided by allocated
GPUs. For cache reuse divide the increase in prefix-cache hit tokens by the
increase in queried tokens when the denominator is positive. Record model revision,
GPU topology, driver, idle/load wall power or rental price and cost per completed
answer. Repeat each trial at least three times and report the spread. Keep cold
startup, quality of real answers and synthetic load measurements separate.

Inspect live metrics through the same port-forward at `/metrics`. For time
series, the existing `make monitor` installs Prometheus/Grafana on a node
labelled `personal-vllm.io/role=control` and discovers this Service.
The next experiment after TP is two independent replicas for concurrent users;
a replica has its own KV cache. The [Ray pipeline example](distributed/README.md)
is a separate multi-node lab for access to a fast interconnect.

## Stop and verify

```bash
kubectl -n inference scale deploy/personal-llm --replicas=0
kubectl -n inference get pods -l app=personal-llm
```

Reapply a profile to serve again. Downloaded weights remain on disk. Offline CI
checks manifest rendering and configuration consistency. GPU compatibility,
model quality and performance require measurements on the selected hardware.
