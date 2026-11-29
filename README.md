# Personal vLLM on a $20 monthly budget

**No owned GPU or always-on VPS required.** Run the gateway on a CPU laptop
while you work. A private Modal Function loads your open weights into your
own vLLM container when it receives a chat request. Its minimum replica count
is zero and its idle window is 60 seconds. Closing the laptop stops the local
gateway. Remote work already accepted can continue until completion or timeout.

```
IDE → localhost bridge + SQLite budget ledger → private Modal Function → vLLM on L40S
```

Start with the pinned Qwen3.8-27B AWQ INT4 checkpoint, alias `general`,
on one 48 GB L40S with a 16K context. Use `coding` explicitly to compare
Nanbeige4.3-33B-INT4 on two A10s with tensor parallelism. Both endpoints
scale independently. KV prefix reuse lasts for the lifetime of the warm
engine; model files persist between sessions on a separate volume.
[Qwen model](https://huggingface.co/Qwen/Qwen3.8-27B) ·
[Quantized weights](https://huggingface.co/cyankiwi/Qwen3.8-27B-AWQ-INT4) ·
[Coding model](https://huggingface.co/Nanbeige/Nanbeige4.3-33B-INT4)

## Start and stop a chat session

On a CPU machine with Bash and Python 3.12, install the clients once:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install modal fastapi==0.115.12 httpx==0.28.1 kubernetes==32.0.1 uvicorn==0.34.2
cp .env.example .env
chmod 600 .env
modal setup
```

Verify the remaining included compute and set your workspace budget in Modal
before deploying. When ready to use the provider, run `make modal` once.
Create a Modal proxy auth token. In `.env`, fill in the two endpoint URLs from
deployment, the proxy key and secret, and a fresh `BRIDGE_KEY` (generate one
with `openssl rand -hex 32`). Adjust the estimate limits to your allowance.

```bash
make session
```

Configure an OpenAI-compatible chat client with base URL
`http://127.0.0.1:8080/general/v1`, model `general`, and the local bridge key.
For the coding comparison use `http://127.0.0.1:8080/coding/v1` and model
`coding`. Discovery is local. To exercise a real chat from another shell:

```bash
set -a; source .env; set +a
GATEWAY_KEY="$BRIDGE_KEY" BASE_URL=http://127.0.0.1:8080/general/v1 bash benchmarks/smoke.sh general
```

Stop the bridge with Ctrl-C after work. Check the Modal dashboard for zero
running containers after the idle window. The endpoint stays deployed for
the next session. `modal app stop personal-vllm` takes both endpoints offline.
The local ledger persists under `~/.local/state/personal-vllm` by default.

## What $20 buys

At the Modal list prices checked on November 29, 2026, the general profile's
requested resources cost roughly **$2.27 per billed hour**:
L40S $1.95, four CPU cores $0.19 and 16 GiB RAM $0.13. Actual CPU and memory
usage can increase charges. With $15 for compute and $5 reserved for other
charges, this gives about **6.6 billed hours/month**, before credits. This
includes cold starts and the idle window. The published Starter plan includes
$30/month in compute; if the account shows the full grant available, it adds
about 13 hours at that rate. Verify account balance before counting it.
[Modal pricing and billing rules](https://modal.com/pricing)

The sample config sets a shared **gross** $15 compute estimate plus individual
provider ceilings. The bridge reserves a Vast lease or a Modal request before
admission. The total includes earlier reservations in the same SQLite file
and UTC month. Credits are never inferred. For example, with a confirmed $30
grant dedicated to this project and $15 available for paid compute, a single
ledger can allow $45 gross/shared and $45 Modal, keeping Vast at $15 or less.
Provider-native limits and invoices cover charges made outside the bridge.
Separate laptop/cluster ledgers do not communicate: split the allowance between
them, including manual rentals, storage, egress and tax. Avoid assigning the
full paid allowance to both.

## Book a GPU worker for a lab or a long session

For a Kubernetes experiment, run the K3s control plane on a CPU-only Linux
machine during the session. Join a rented Vast Ubuntu **KVM VM** over Tailscale.
The `quality-vast` route runs the same pinned Qwen checkpoint on one RTX 5090
(32 GB), initially with an 8K context and one sequence. For TP experiments
choose a single VM with two compatible GPUs. TP across internet providers adds
communication latency to each decode step. Modal remains a separate endpoint.
[Cluster setup and shutdown](CLOUD.md) · [Vast VM requirements](https://docs.vast.ai/guides/instances/virtual-machines)

Read-only Vast listings on November 29 showed single RTX 5090 VM offers around
$0.70–0.80/hour before adjusting disk size, taxes and transfer. The sampled
storage rates ranged from $0.13 to $0.40 per GB/month. Holding 100 GB on a
stopped machine for a full month can cost **$13–40 for disk alone**. Recheck
the full price for your chosen disk in the VM template. A $3 experiment at a
final whole-host rate of $0.80/hour buys at most 3h45m including setup, before
other charges. KVM startup can take 30 minutes or longer; the bridge readiness
wait is 15 minutes. Verify a manual cold start and stop before enabling
autostart. If boot time exceeds that window, use the manual lab for a scheduled
session. Keep the control plane up until the provider confirms shutdown.
Stopping a VM preserves billable disk. After saving your results, decide
whether to destroy the rental and redownload weights next time.
[Vast marketplace](https://cloud.vast.ai/) · [Billing](https://docs.vast.ai/guides/reference/billing)

## Decide whether it can replace your subscription

Before switching, save example answers to **your** recurring tasks from the
current subscription. Use the same context, tool permissions and acceptance
tests on Qwen and Nanbeige. Include a Russian-language task, a real repository
change with executable tests, and a multi-step tool call. Record success on
the first try, retries, time to a usable answer, and invoice cost per accepted
task. The tasks and rubrics in [benchmarks/tasks.jsonl](benchmarks/tasks.jsonl)
provide a starting point. Model-card scores cannot establish parity on your work.

For the portfolio, run the [cache, batching and same-host TP experiments](LAB.md)
on a rented worker. Record p95 time to first token, tokens/s/GPU, cache hits
and cost per accepted answer. These map directly to the [GoodData inference engineering role](https://jobs.ashbyhq.com/gooddata/bd37f7fc-4a58-4661-babd-62ac60fdf8e2).
The configurations are checked offline. GPU fit, tool calls, provider lifecycle
and real workload quality still require a live session.
