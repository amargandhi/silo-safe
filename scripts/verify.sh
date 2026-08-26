#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cache_dir="${UV_CACHE_DIR:-/tmp/silo-safe-uv-cache}"

cd "$repo_dir/apps/agent"
UV_CACHE_DIR="$cache_dir" uv sync --frozen --python 3.12 --extra dev
UV_CACHE_DIR="$cache_dir" uv run --frozen --python 3.12 pytest -q
UV_CACHE_DIR="$cache_dir" uv run --frozen --python 3.12 flwr build

cd "$repo_dir/apps/federated"
UV_CACHE_DIR="$cache_dir" uv sync --frozen --python 3.12 --extra dev --extra simulation
UV_CACHE_DIR="$cache_dir" uv run --frozen --python 3.12 pytest -q
UV_CACHE_DIR="$cache_dir" uv run --frozen --python 3.12 flwr build

cmp "$repo_dir/apps/agent/silo_safe_agent/contracts.py" \
  "$repo_dir/apps/federated/silo_safe_federated/contracts.py"
cmp "$repo_dir/apps/agent/silo_safe_agent/gate.py" \
  "$repo_dir/apps/federated/silo_safe_federated/gate.py"

if ! command -v rg >/dev/null 2>&1; then
  echo "ripgrep (rg) is required for the release scan" >&2
  exit 1
fi

secret_pattern='(FLWR_MODEL_API''_KEY[[:space:]]*=|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16}|Bearer[[:space:]]+[A-Za-z0-9._-]{20,}|[a-f0-9]{64}[[:space:]]*#)'
if rg -n --hidden \
  --glob '!.git/**' --glob '!**/.venv/**' --glob '!**/uv.lock' \
  "$secret_pattern" \
  "$repo_dir"; then
  echo "Potential secret material found" >&2
  exit 1
fi

echo "PASS: tests, Flower builds, contract parity, and focused secret scan"
