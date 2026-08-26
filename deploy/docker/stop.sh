#!/usr/bin/env bash
set -euo pipefail

containers=(
  silo-safe-superexec-client-a
  silo-safe-superexec-client-b
  silo-safe-superexec-server
  silo-safe-supernode-a
  silo-safe-supernode-b
  silo-safe-superlink
)

for container in "${containers[@]}"; do
  docker rm --force "$container" >/dev/null 2>&1 || true
done
for network in silo-safe-control silo-safe-node-a silo-safe-node-b; do
  docker network rm "$network" >/dev/null 2>&1 || true
done

echo "Stopped only the SiloSafe Flower containers and networks"
