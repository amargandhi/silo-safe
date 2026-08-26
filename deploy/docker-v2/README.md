# Isolated V2 three-SuperNode deployment

V2 uses different names and port `9193`, so the proven V1 deployment on
`9093` can remain live while V2 is built and tested.

```text
silo-safe-v2-superlink
├── silo-safe-v2-supernode-a ── client-a ── hospital-a:ro
├── silo-safe-v2-supernode-b ── client-b ── hospital-b:ro
└── silo-safe-v2-supernode-c ── client-c ── hospital-c:ro
    server SuperExec: ClaimGuard + baked offline DeBERTa NLI
```

The first image build downloads the immutable 369 MB safetensors checkpoint at
revision `6f5cf0a2b59cabb106aca4c287eed12e357e90eb`. The image then runs an
NLI preflight with networking disabled. Every later runtime load is local-only.

## Deterministic worker replay with real NLI

```bash
./deploy/docker-v2/start.sh
./deploy/docker-v2/verify-boundary.sh
./deploy/docker-v2/run.sh conflict
./deploy/docker-v2/run.sh harmonized
./deploy/docker-v2/run.sh timeout
```

`deterministic` labels only the worker extraction. ClaimGuard still invokes the
real baked NLI model for all three `escalation_procedure` pairs.

## Three provider-backed workers

Exact endpoint URLs and provider model identifiers must be confirmed with the
event team. Do not put keys in this repository.

```bash
export SILOSAFE_EXTRACTION_MODE=model
export FLWR_MODEL_API_ENDPOINT_A="https://confirmed-a.example/v1/responses"
export SILOSAFE_MODEL_A="confirmed/minimax-model-id"
export SILOSAFE_MODEL_LABEL_A="MiniMax-M3"
export SILOSAFE_MODEL_KEY_FILE_A="$PWD/deploy/docker-v2/secrets/a.key"

export FLWR_MODEL_API_ENDPOINT_B="https://confirmed-b.example/v1/responses"
export SILOSAFE_MODEL_B="confirmed/glm-model-id"
export SILOSAFE_MODEL_LABEL_B="GLM-5.2"
export SILOSAFE_MODEL_KEY_FILE_B="$PWD/deploy/docker-v2/secrets/b.key"

export FLWR_MODEL_API_ENDPOINT_C="https://confirmed-c.example/v1/responses"
export SILOSAFE_MODEL_C="confirmed/qwen-model-id"
export SILOSAFE_MODEL_LABEL_C="Qwen3.5 397B"

./deploy/docker-v2/start.sh
./deploy/docker-v2/run.sh conflict
```

Key files are optional for providers that do not require a key. When supplied,
they are mounted read-only into exactly one ClientApp container. The model
failure path never substitutes deterministic extraction while claiming a model
ran.

`stop.sh` removes only V2 containers and networks. It leaves the distinct
`silo-safe-v2-state` evidence volume and every V1 resource untouched.
