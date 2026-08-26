#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cache_dir="${UV_CACHE_DIR:-/tmp/silo-safe-v2-uv-cache}"

bash "$repo_dir/scripts/verify.sh"

cd "$repo_dir/apps/federated-v2"
UV_CACHE_DIR="$cache_dir" uv sync --frozen --python 3.12 --extra dev
UV_CACHE_DIR="$cache_dir" uv run --frozen --python 3.12 pytest -q
UV_CACHE_DIR="$cache_dir" uv run --frozen --python 3.12 flwr build

cmp "$repo_dir/apps/federated-v2/silo_safe_federated_v2/contracts.py" \
  "$repo_dir/apps/agent/silo_safe_agent/v2_contracts.py"

bash -n \
  "$repo_dir/deploy/docker-v2/start.sh" \
  "$repo_dir/deploy/docker-v2/run.sh" \
  "$repo_dir/deploy/docker-v2/stop.sh" \
  "$repo_dir/deploy/docker-v2/verify-boundary.sh"

echo "PASS: retained V1 checks plus V2 tests, Flower build, contract parity, and shell validation"
