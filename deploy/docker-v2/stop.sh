#!/usr/bin/env bash
set -euo pipefail

containers=(
  silo-safe-v2-superexec-client-a
  silo-safe-v2-superexec-client-b
  silo-safe-v2-superexec-client-c
  silo-safe-v2-superexec-server
  silo-safe-v2-supernode-a
  silo-safe-v2-supernode-b
  silo-safe-v2-supernode-c
  silo-safe-v2-superlink
)

for container in "${containers[@]}"; do
  docker rm --force "$container" >/dev/null 2>&1 || true
done
for network in silo-safe-v2-control silo-safe-v2-node-a silo-safe-v2-node-b silo-safe-v2-node-c; do
  docker network rm "$network" >/dev/null 2>&1 || true
done

echo "Stopped only the SiloSafe V2 containers and networks; V1 was not touched"
