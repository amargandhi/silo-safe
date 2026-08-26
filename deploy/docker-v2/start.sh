#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_dir="$(cd "$script_dir/../.." && pwd)"
app_dir="$repo_dir/apps/federated-v2"
control_network="silo-safe-v2-control"
node_a_network="silo-safe-v2-node-a"
node_b_network="silo-safe-v2-node-b"
node_c_network="silo-safe-v2-node-c"
image="silo-safe-v2-superexec:1.35.0"
mode="${SILOSAFE_EXTRACTION_MODE:-deterministic}"

if [[ "$mode" != "deterministic" && "$mode" != "model" ]]; then
  echo "SILOSAFE_EXTRACTION_MODE must be deterministic or model" >&2
  exit 2
fi

if [[ "$mode" == "model" ]]; then
  required=(
    FLWR_MODEL_API_ENDPOINT_A SILOSAFE_MODEL_A
    FLWR_MODEL_API_ENDPOINT_B SILOSAFE_MODEL_B
    FLWR_MODEL_API_ENDPOINT_C SILOSAFE_MODEL_C
  )
  for name in "${required[@]}"; do
    if [[ -z "${!name:-}" ]]; then
      echo "$name is required for V2 model mode" >&2
      exit 2
    fi
  done
  optional_keys=(
    SILOSAFE_MODEL_KEY_FILE_A
    SILOSAFE_MODEL_KEY_FILE_B
    SILOSAFE_MODEL_KEY_FILE_C
  )
  for name in "${optional_keys[@]}"; do
    key_file="${!name:-}"
    if [[ -n "$key_file" && ( ! -f "$key_file" || ! -r "$key_file" ) ]]; then
      echo "$name must name a readable regular file when provided" >&2
      exit 2
    fi
  done
fi

containers=(
  silo-safe-v2-superlink
  silo-safe-v2-supernode-a
  silo-safe-v2-supernode-b
  silo-safe-v2-supernode-c
  silo-safe-v2-superexec-server
  silo-safe-v2-superexec-client-a
  silo-safe-v2-superexec-client-b
  silo-safe-v2-superexec-client-c
)

for container in "${containers[@]}"; do
  docker rm --force "$container" >/dev/null 2>&1 || true
done

for network in "$control_network" "$node_a_network" "$node_b_network" "$node_c_network"; do
  if ! docker network inspect "$network" >/dev/null 2>&1; then
    docker network create --driver bridge "$network" >/dev/null
  fi
done

docker volume create silo-safe-v2-state >/dev/null
docker run --rm \
  --user root \
  --volume silo-safe-v2-state:/state \
  --entrypoint chown \
  flwr/superlink:1.35.0 \
  -R 49999:49999 /state

docker build \
  --build-arg FLWR_VERSION=1.35.0 \
  --file "$script_dir/superexec.Dockerfile" \
  --tag "$image" \
  "$app_dir"

docker run --rm --detach \
  --network "$control_network" \
  --name silo-safe-v2-superlink \
  --publish 127.0.0.1:9193:9093 \
  --volume silo-safe-v2-state:/state \
  flwr/superlink:1.35.0 \
  --insecure \
  --isolation process \
  --database /state/silo-safe-v2.db \
  --host 0.0.0.0 \
  --port 8000 >/dev/null

docker network connect "$node_a_network" silo-safe-v2-superlink
docker network connect "$node_b_network" silo-safe-v2-superlink
docker network connect "$node_c_network" silo-safe-v2-superlink

docker run --rm --detach \
  --network "$node_a_network" \
  --name silo-safe-v2-supernode-a \
  flwr/supernode:1.35.0 \
  --insecure \
  --superlink silo-safe-v2-superlink:9092 \
  --node-config 'partition-id=0 num-partitions=3 silo-id="hospital-a"' \
  --host 0.0.0.0 \
  --port 9094 \
  --isolation process >/dev/null

docker run --rm --detach \
  --network "$node_b_network" \
  --name silo-safe-v2-supernode-b \
  flwr/supernode:1.35.0 \
  --insecure \
  --superlink silo-safe-v2-superlink:9092 \
  --node-config 'partition-id=1 num-partitions=3 silo-id="hospital-b"' \
  --host 0.0.0.0 \
  --port 9094 \
  --isolation process >/dev/null

docker run --rm --detach \
  --network "$node_c_network" \
  --name silo-safe-v2-supernode-c \
  flwr/supernode:1.35.0 \
  --insecure \
  --superlink silo-safe-v2-superlink:9092 \
  --node-config 'partition-id=2 num-partitions=3 silo-id="hospital-c"' \
  --host 0.0.0.0 \
  --port 9094 \
  --isolation process >/dev/null

docker run --rm --detach \
  --network "$control_network" \
  --name silo-safe-v2-superexec-server \
  "$image" \
  --insecure \
  --plugin-type serverapp \
  --appio-api-address silo-safe-v2-superlink:8000 >/dev/null

client_a_env=(--env SILOSAFE_DATA_DIR=/data --env SILOSAFE_MODEL_TIMEOUT="${SILOSAFE_MODEL_TIMEOUT:-20}")
client_b_env=(--env SILOSAFE_DATA_DIR=/data --env SILOSAFE_MODEL_TIMEOUT="${SILOSAFE_MODEL_TIMEOUT:-20}")
client_c_env=(--env SILOSAFE_DATA_DIR=/data --env SILOSAFE_MODEL_TIMEOUT="${SILOSAFE_MODEL_TIMEOUT:-20}")

if [[ "$mode" == "model" ]]; then
  client_a_env+=(
    --env FLWR_MODEL_API_ENDPOINT="$FLWR_MODEL_API_ENDPOINT_A"
    --env SILOSAFE_MODEL="$SILOSAFE_MODEL_A"
    --env SILOSAFE_MODEL_LABEL="${SILOSAFE_MODEL_LABEL_A:-$SILOSAFE_MODEL_A}"
  )
  client_b_env+=(
    --env FLWR_MODEL_API_ENDPOINT="$FLWR_MODEL_API_ENDPOINT_B"
    --env SILOSAFE_MODEL="$SILOSAFE_MODEL_B"
    --env SILOSAFE_MODEL_LABEL="${SILOSAFE_MODEL_LABEL_B:-$SILOSAFE_MODEL_B}"
  )
  client_c_env+=(
    --env FLWR_MODEL_API_ENDPOINT="$FLWR_MODEL_API_ENDPOINT_C"
    --env SILOSAFE_MODEL="$SILOSAFE_MODEL_C"
    --env SILOSAFE_MODEL_LABEL="${SILOSAFE_MODEL_LABEL_C:-$SILOSAFE_MODEL_C}"
  )
  if [[ -n "${SILOSAFE_MODEL_KEY_FILE_A:-}" ]]; then
    client_a_env+=(--env FLWR_MODEL_API_KEY_FILE=/run/secrets/model-api-key --volume "$SILOSAFE_MODEL_KEY_FILE_A:/run/secrets/model-api-key:ro")
  fi
  if [[ -n "${SILOSAFE_MODEL_KEY_FILE_B:-}" ]]; then
    client_b_env+=(--env FLWR_MODEL_API_KEY_FILE=/run/secrets/model-api-key --volume "$SILOSAFE_MODEL_KEY_FILE_B:/run/secrets/model-api-key:ro")
  fi
  if [[ -n "${SILOSAFE_MODEL_KEY_FILE_C:-}" ]]; then
    client_c_env+=(--env FLWR_MODEL_API_KEY_FILE=/run/secrets/model-api-key --volume "$SILOSAFE_MODEL_KEY_FILE_C:/run/secrets/model-api-key:ro")
  fi
fi

docker run --rm --detach \
  --network "$node_a_network" \
  --name silo-safe-v2-superexec-client-a \
  --volume "$repo_dir/demo-data-v2/hospital-a:/data:ro" \
  "${client_a_env[@]}" \
  "$image" \
  --insecure \
  --plugin-type clientapp \
  --appio-api-address silo-safe-v2-supernode-a:9094 >/dev/null

docker run --rm --detach \
  --network "$node_b_network" \
  --name silo-safe-v2-superexec-client-b \
  --volume "$repo_dir/demo-data-v2/hospital-b:/data:ro" \
  "${client_b_env[@]}" \
  "$image" \
  --insecure \
  --plugin-type clientapp \
  --appio-api-address silo-safe-v2-supernode-b:9094 >/dev/null

docker run --rm --detach \
  --network "$node_c_network" \
  --name silo-safe-v2-superexec-client-c \
  --volume "$repo_dir/demo-data-v2/hospital-c:/data:ro" \
  "${client_c_env[@]}" \
  "$image" \
  --insecure \
  --plugin-type clientapp \
  --appio-api-address silo-safe-v2-supernode-c:9094 >/dev/null

for container in "${containers[@]}"; do
  if [[ "$(docker inspect --format '{{.State.Running}}' "$container")" != "true" ]]; then
    echo "$container did not remain running" >&2
    exit 1
  fi
done

ready=false
for _attempt in {1..45}; do
  activated_nodes="$(docker logs silo-safe-v2-superlink 2>&1 | grep -o 'Activated node_id=[0-9]*' | sort -u | wc -l | tr -d ' ' || true)"
  if [[ "$activated_nodes" -ge 3 ]]; then
    ready=true
    break
  fi
  sleep 1
done
if [[ "$ready" != "true" ]]; then
  echo "V2 SuperLink did not register three SuperNodes within 45 seconds" >&2
  exit 1
fi

docker exec silo-safe-v2-superexec-server python -m silo_safe_federated_v2.nli
echo "SiloSafe V2 is running on 127.0.0.1:9193 with extraction mode: $mode"
