#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_dir="$(cd "$script_dir/../.." && pwd)"

for container in silo-safe-superexec-client-a silo-safe-superexec-client-b; do
  if [[ "$(docker inspect --format '{{.State.Running}}' "$container")" != "true" ]]; then
    echo "$container is not running" >&2
    exit 1
  fi
  mount="$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}|{{.Mode}}{{end}}{{end}}' "$container")"
  expected_source="$repo_dir/demo-data/hospital-a|ro"
  expected_network="silo-safe-node-a"
  if [[ "$container" == "silo-safe-superexec-client-b" ]]; then
    expected_source="$repo_dir/demo-data/hospital-b|ro"
    expected_network="silo-safe-node-b"
  fi
  if [[ "$mount" != "$expected_source" ]]; then
    echo "$container does not have its exact silo read-only /data mount" >&2
    exit 1
  fi
  networks="$(docker inspect --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}' "$container")"
  if [[ "$networks" != "$expected_network " ]]; then
    echo "$container is attached to an unexpected network" >&2
    exit 1
  fi
done

for container in silo-safe-superexec-client-a silo-safe-superexec-client-b; do
  file_count="$(docker exec "$container" find /data -maxdepth 1 -type f -name '*.json' | wc -l | tr -d ' ')"
  if [[ "$file_count" != "3" ]]; then
    echo "$container does not see exactly its three scenario files" >&2
    exit 1
  fi
done

echo "PASS: ClientApps have exact read-only silo mounts and separate Docker networks"
