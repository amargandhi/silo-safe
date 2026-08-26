#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_dir="$(cd "$script_dir/../.." && pwd)"

for suffix in a b c; do
  container="silo-safe-v2-superexec-client-$suffix"
  if [[ "$(docker inspect --format '{{.State.Running}}' "$container")" != "true" ]]; then
    echo "$container is not running" >&2
    exit 1
  fi
  expected_source="$repo_dir/demo-data-v2/hospital-$suffix|ro"
  mount="$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}|{{.Mode}}{{end}}{{end}}' "$container")"
  if [[ "$mount" != "$expected_source" ]]; then
    echo "$container does not have its exact read-only silo mount" >&2
    exit 1
  fi
  expected_network="silo-safe-v2-node-$suffix"
  networks="$(docker inspect --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}' "$container")"
  if [[ "$networks" != "$expected_network " ]]; then
    echo "$container is attached to an unexpected network" >&2
    exit 1
  fi
  file_count="$(docker exec "$container" find /data -maxdepth 1 -type f -name '*.json' | wc -l | tr -d ' ')"
  if [[ "$file_count" != "3" ]]; then
    echo "$container does not see exactly its three scenario files" >&2
    exit 1
  fi
done

docker exec silo-safe-v2-superexec-server python -m silo_safe_federated_v2.nli >/dev/null
echo "PASS: V2 has three exact read-only silo mounts, separate networks, and ready offline NLI"
