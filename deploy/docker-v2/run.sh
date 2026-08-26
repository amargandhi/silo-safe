#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_dir="$(cd "$script_dir/../.." && pwd)"
scenario="${1:-conflict}"
mode="${SILOSAFE_EXTRACTION_MODE:-deterministic}"

if [[ "$scenario" != "conflict" && "$scenario" != "harmonized" && "$scenario" != "timeout" ]]; then
  echo "scenario must be conflict, harmonized, or timeout" >&2
  exit 2
fi
if [[ "$mode" != "deterministic" && "$mode" != "model" ]]; then
  echo "SILOSAFE_EXTRACTION_MODE must be deterministic or model" >&2
  exit 2
fi

export FLWR_HOME="$script_dir/flwr-home"
export UV_CACHE_DIR="${UV_CACHE_DIR:-/tmp/silo-safe-v2-uv-cache}"

cd "$repo_dir/apps/federated-v2"
uv run --frozen --python 3.12 flwr run . silo-safe-v2-docker \
  --run-config \
  "scenario=\"$scenario\" extraction-mode=\"$mode\" runtime-profile=\"container-demo\"" \
  --stream
