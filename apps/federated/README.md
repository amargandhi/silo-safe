# SiloSafe Federated Proof

This separate Flower Framework application runs the same typed `SiloReport`
and deterministic gate across two simulated SuperNodes.

Each `ClientApp` uses its simulation `partition-id` to choose one fictional
local fixture, produces a deterministic minimized report, and returns that
report in a Flower `query.extract` message. The `ServerApp` accepts exactly two
distinct replies and prints/stores the sanitized `CaseReport`.

This is supporting architecture evidence. Both virtual nodes run on one host,
the fixtures are synthetic and packaged in one FAB, and this project is not
connected to the AgentApp chat path.

The deterministic relation and disclosure design was informed by the earlier
teammate prototype ClaimGuard, with permission. SiloSafe is a new implementation.
Public source: https://github.com/amargandhi/silo-safe

```bash
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv sync --python 3.12 --extra dev --extra simulation
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run pytest
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr build
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr run . local \
  --federation-config 'num-supernodes=2 client-resources-num-cpus=1' \
  --run-config 'scenario="conflict"'
```
