#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
source .env
set +a
: "${BRIDGE_KEY:?Set BRIDGE_KEY in .env}"
: "${MODAL_GENERAL_URL:?Set the deployed general endpoint URL}"
: "${MODAL_PROXY_KEY:?Set the Modal proxy key}"
: "${MODAL_PROXY_SECRET:?Set the Modal proxy secret}"
umask 077
state="${XDG_STATE_HOME:-$HOME/.local/state}/personal-vllm"
mkdir -p "$state"
export LEDGER_PATH="$state/ledger.sqlite" PROFILES_PATH="$PWD/models/profiles.json"
export BRIDGE_MODAL_ONLY=1 VAST_AUTOSTART=false
exec python -m uvicorn bridge:app --app-dir controller --host 127.0.0.1 --port 8080 --workers 1
