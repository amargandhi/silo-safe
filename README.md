# SiloSafe — Private Agreement Council

SiloSafe lets three separated teams compare their rules without giving the
final conversational model their raw documents. Each team produces a small,
strictly validated claim report. ClaimGuard compares those reports, a required
offline NLI model checks the one free-text rule, and deterministic policy code
returns one of three outcomes:

- `INCOMPLETE` — a required report, model result, or field is unavailable;
- `HOLD` — the reports are complete but conflict or remain uncertain;
- `READY_FOR_HUMAN_REVIEW` — all required comparisons agree; a human must still
  decide what to do.

The datasets are fictional hospital protocols. This is decision support and a
privacy-minimizing architecture demo, not clinical advice or protocol approval.

## V1 remains the safe demo

The proven two-silo V1 commands and deployment are retained under
`apps/agent`, `apps/federated`, and `deploy/docker`. The V2 work uses separate
paths, container names, networks, storage, and host port, so both versions can
run at the same time:

| Version | Purpose | Containers | SuperLink port |
| --- | --- | --- | --- |
| V1 | stable rehearsal and fallback | `silo-safe-*` | `9093` |
| V2 | three-silo ClaimGuard + NLI | `silo-safe-v2-*` | `9193` |

Stopping or restarting V2 does not target a V1 resource.

## Hackathon track and key demo

Enter **Track 2: Open Exploration**. The key demonstration is not merely three
models producing summaries. It is a visible proof that:

1. three node-scoped workers see three different datasets;
2. only minimized typed claims cross the node boundary;
3. a majority baseline hides Hospital B's dissent;
4. ClaimGuard retains every dissenting edge and a real pinned NLI model checks
   semantic wording;
5. missing or uncertain evidence fails closed;
6. the Flower Agent chat receives only the validated V2 `CaseReport` and can
   explain it without seeing the source records;
7. an optional Jetson OCR event can be compared as an untrusted amendment while
   the original `HOLD` verdict remains unchanged.

The final model cannot change the stored code-emitted verdict.

## V2 architecture

```text
hospital A:ro -> SuperNode A -> ClientApp A --\
hospital B:ro -> SuperNode B -> ClientApp B ----> strict 3-report validator
hospital C:ro -> SuperNode C -> ClientApp C --/              |
                                                             v
                                              ClaimGuard structural checks
                                                             |
                                                   free-text pairs only
                                                             v
                                               pinned offline DeBERTa NLI
                                                             |
                                              deterministic fail-closed gate
                                                             |
                                              sanitized V2 CaseReport
                                                             |
                                              Flower AgentApp `/ingest`
                                                             |
                                              conversational explanation
```

`apps/federated-v2` is the real three-SuperNode data path. The canonical Docker
deployment has three separate read-only dataset mounts and three separate
ClientApp execution containers. It is a shared-host demonstration, not a claim
of confidential computing or organizational isolation.

`apps/agent` retains `/run conflict|harmonized|timeout` for V1 and adds
`/ingest <base64url-case-report>` for the V2 handoff. The ingest path validates
the schema, policy, content hash, three-node receipt, NLI receipt, and size
before storing the report. Follow-up questions reuse the stored report without
rerunning workers or NLI.

`addons/jetson-ocr` is the optional hardware bonus. It follows the V1 safety
design: explicit `--edge-silo` activation, confidence and clock checks, no image
transmission, and a `NOT_APPLIED` proposal link. V2 compares the proposed value
with all three silo values and gives the final model only that sanitized link.

## Keep rehearsing V1

```bash
./deploy/docker/start.sh
./deploy/docker/verify-boundary.sh
./deploy/docker/run.sh conflict
./deploy/docker/run.sh harmonized
./deploy/docker/run.sh timeout
```

For the Flower Agent path:

```bash
cd apps/agent
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv sync --python 3.12 --extra dev
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run pytest
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr build
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr run . supergrid \
  --run-config 'agent.input="/run conflict"' --stream
```

## Run V2 alongside it

```bash
./deploy/docker-v2/start.sh
./deploy/docker-v2/verify-boundary.sh
./deploy/docker-v2/run.sh conflict
./deploy/docker-v2/run.sh harmonized
./deploy/docker-v2/run.sh timeout
```

The first V2 image build bakes the pinned NLI checkpoint. Runtime inference is
local-only and fails closed if the model is missing or unusable. Deterministic
replay is the reliable worker-extraction demo mode; it does not replace the real
NLI comparison. Provider-backed MiniMax, GLM, and Qwen worker mode is available
after the event team confirms the exact endpoints and model identifiers. Keys
remain in ignored read-only files and are never committed.

See [docs/v2/DEMO.md](docs/v2/DEMO.md) for the staged demonstration,
[docs/v2/LIVE_TEST_NOW.md](docs/v2/LIVE_TEST_NOW.md) for the shortest test path,
[deploy/docker-v2/README.md](deploy/docker-v2/README.md) for setup, and
[evidence/v2/RUNTIME_RESULTS.md](evidence/v2/RUNTIME_RESULTS.md) for observed
run IDs, scores, hashes, and failure evidence.

## Verification

```bash
./scripts/verify-v2.sh
```

This runs the retained V1 checks plus V2 AgentApp and federated tests, Flower
builds, contract parity, shell validation, and the focused secret scan. Live
container boundaries are checked separately with
`./deploy/docker-v2/verify-boundary.sh`.

## Honest privacy boundary

- loaded fixture records and node-local quotes are not included in the wire
  report, NLI receipt, final CaseReport, or AgentApp handoff;
- evidence tokens are opaque reproducibility hashes, not source quotations or
  authenticity proofs;
- ordinary text that a user types into chat still goes to the final chat model;
- synthetic fixtures contain hidden expected values for a reliable evaluation
  harness, not a general production extractor;
- the prototype does not claim differential privacy, formal non-interference,
  confidential computing, production security, or clinical safety.

License: Apache-2.0. See [ATTRIBUTION.md](ATTRIBUTION.md).
