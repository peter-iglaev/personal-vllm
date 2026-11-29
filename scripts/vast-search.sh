#!/usr/bin/env bash
set -euo pipefail
: "${VAST_API_KEY:?Set key}"
# Read-only discovery; these results do not prove KVM support.
vastai search offers 'gpu_name=RTX_5090 num_gpus=1 vms_enabled=true verified=true rentable=true' -o dph_total --api-key "$VAST_API_KEY"
echo "Inspect total cost, storage, reliability, GPU topology and KVM template compatibility in the console."

