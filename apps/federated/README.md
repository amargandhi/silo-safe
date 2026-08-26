# SiloSafe Federated Proof

This separate Flower Framework application runs the same typed `SiloReport`
and deterministic gate across two SuperNodes.

Each `ClientApp` requires matching `partition-id` and `silo-id` node
configuration, loads only its mounted fictional dataset, and returns exactly
one strict `SiloReport` JSON object in a Flower `query.extract` message. The
`ServerApp` accepts exactly two distinct replies and prints/stores the
sanitized `CaseReport`.

The canonical demo uses two SuperNode containers and separate ClientApp
execution containers. Hospital A and Hospital B have different read-only data
mounts and different Docker networks. Everything still runs on one host and
Docker daemon, and this project is not connected to the AgentApp chat path.
The federated FAB intentionally contains no raw fixtures.

`extraction-mode="deterministic"` is the reliable offline replay.
`extraction-mode="model"` calls one configured Open Responses endpoint from
each ClientApp. Provider failure, malformed output, bad grounding, or missing
coverage yields `INCOMPLETE`; there is no silent deterministic substitution.

The deterministic relation and disclosure design was informed by the earlier
teammate prototype ClaimGuard, with permission. SiloSafe is a new implementation.
Public source: https://github.com/amargandhi/silo-safe

```bash
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv sync --python 3.12 --extra dev --extra simulation
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run pytest
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr build
cd ../..
./deploy/docker/start.sh
./deploy/docker/verify-boundary.sh
./deploy/docker/run.sh conflict
```
