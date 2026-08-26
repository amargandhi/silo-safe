# Containerized two-SuperNode deployment

This deployment follows Flower's Deployment Runtime layout with one SuperLink,
two SuperNodes, and separate SuperExec processes for the ServerApp and each
ClientApp. It uses Flower `1.35.0` images.

Each ClientApp container receives a different read-only `/data` mount and its
own Docker network. Hospital A's container does not mount Hospital B's fixture
directory or join Hospital B's network, and vice versa. The SuperLink joins the
control and both node networks because it coordinates both sides. Everything
still shares one developer laptop and Docker daemon, so this is stronger
process, mount, and network separation than simulation—not a production
hospital security boundary.

SuperLink state is stored in the named Docker volume `silo-safe-state`, so run
IDs, status, and logs survive a normal `stop.sh`/`start.sh` cycle. The stop
script deliberately leaves that evidence volume intact. This was verified on
2026-08-26 by recovering completed run `16589372058570404765` after a full
six-container restart.

## Deterministic rehearsal

```bash
./deploy/docker/start.sh
./deploy/docker/verify-boundary.sh
./deploy/docker/run.sh conflict
./deploy/docker/run.sh harmonized
./deploy/docker/run.sh timeout
./deploy/docker/stop.sh
```

## Dataset-local model mode

Model mode calls an Open Responses-compatible `/responses` endpoint separately
from each ClientApp container. Configure secrets in the shell or an untracked
secret manager; never put them in this repository.

```bash
export SILOSAFE_EXTRACTION_MODE=model
export FLWR_MODEL_API_ENDPOINT_A="https://provider-a.example/v1/responses"
export SILOSAFE_MODEL_KEY_FILE_A="$PWD/deploy/docker/secrets/node-a.key"
export SILOSAFE_MODEL_A="confirmed/provider-model-a"
export SILOSAFE_MODEL_LABEL_A="Worker A model"
export FLWR_MODEL_API_ENDPOINT_B="https://provider-b.example/v1/responses"
export SILOSAFE_MODEL_KEY_FILE_B="$PWD/deploy/docker/secrets/node-b.key"
export SILOSAFE_MODEL_B="confirmed/provider-model-b"
export SILOSAFE_MODEL_LABEL_B="Worker B model"

./deploy/docker/start.sh
./deploy/docker/run.sh conflict
```

The run fails closed to `INCOMPLETE` if a model endpoint fails or returns an
ungrounded/incomplete report. It never silently substitutes deterministic data
while claiming that a model ran.

The key files are mounted read-only at `/run/secrets/model-api-key` and are
ignored by Git. Create them with restrictive permissions, and remove or rotate
the temporary event credentials after the event.
