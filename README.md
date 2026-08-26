# SiloSafe — Private Agreement Council

SiloSafe shows how separated teams can discover whether their rules agree
without giving the final conversational model their raw documents.

The demo uses two **fictional hospital protocols**. Two dataset-scoped worker
passes extract typed claims. Deterministic code then returns one of three
verdicts:

- `INCOMPLETE` — a report is missing, malformed, or unavailable;
- `HOLD` — the reports are complete but contain a critical conflict;
- `READY_FOR_HUMAN_REVIEW` — required claims agree and a human may review them.

The final model cannot change the stored, code-emitted gate verdict; it is
instructed to explain that verdict accurately. This is decision support using
synthetic data, not clinical advice or protocol approval.

## The four-minute story

1. Run the `conflict` case: three agreements and three critical conflicts
   produce `HOLD`.
2. Ask a follow-up question: the chat answers from the stored sanitized
   `CaseReport`, without rerunning either worker.
3. Ask for raw sentences: the chat explains that it was not given them.
4. Run `harmonized`: the same gate produces `READY_FOR_HUMAN_REVIEW`.
5. Run `timeout`: one missing silo produces `INCOMPLETE`.
6. Briefly show the supporting two-virtual-SuperNode Flower Framework run.

## Architecture

```text
Fictional protocol A -> dataset-scoped worker A --\
                                                   strict validator
Fictional protocol B -> dataset-scoped worker B --/       |
                                                           v
                                              deterministic conflict gate
                                                           |
                                                           v
                                                sanitized CaseReport
                                                           |
                                                           v
                                                final Flower chat model
```

`apps/agent` is the judged path: one Flower `AgentApp` running on SuperGrid.
Its separation is logical and input-scoped, not a physical security boundary.
SiloSafe sends loaded fixture text only to the applicable worker request; it
does not automatically forward those fixture records or worker quotes to the
final model or persist them in its case report. Ordinary user-written chat text
is still sent to the final model.

`apps/federated` is supporting engineering evidence: a separate Flower
`ServerApp`/`ClientApp` project sends the same minimized report contract across
two simulated SuperNodes. It is not connected to the AgentApp chat path, and a
local simulation is not a claim of organizational isolation.

See [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) for the complete
technical plan and [docs/DEMO.md](docs/DEMO.md) for the live script.

## Quick start

Prerequisites: `uv`, Python 3.11+, and Flower 1.35-compatible access.

### Test and build the AgentApp

```bash
cd apps/agent
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv sync --python 3.12 --extra dev
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run pytest
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr build
```

### Run on SuperGrid

```bash
cd apps/agent
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr login supergrid
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr run . supergrid \
  --run-config 'agent.input="/run conflict"' --stream
```

Use `agent.input="/run harmonized"` or `agent.input="/run timeout"` for the
other prepared cases. The default model can be overridden with
`agent.model="provider/model"`.

`flwr run` is the single-turn smoke test: each invocation starts a separate
series. For the conversational demo after publishing the app and adding it to
your federation, start `uv run flwr chat`, enter
`/federation @amargandhi/workspace`, then send
`@amargandhi/silo-safe /run conflict`. Ask follow-up questions normally in the
same chat; selecting the agent again would start a new series.

### Run the two-virtual-SuperNode proof

```bash
cd apps/federated
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv sync --python 3.12 --extra dev --extra simulation
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run pytest
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr build
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr run . local \
  --federation-config 'num-supernodes=2 client-resources-num-cpus=1' \
  --run-config 'scenario="conflict"'
```

## Privacy and safety boundary

The repository deliberately makes narrow claims:

- SiloSafe does not automatically forward its loaded fixture records or worker
  quotes to the final model; ordinary user-written chat text is still sent;
- evidence tokens are opaque hashes, not quotations;
- missing, malformed, conflicting, or unrecognized critical data fails closed;
- the final state is never an approval;
- test canaries prove raw fixture text is absent from the wire report, final
  model input, and SiloSafe's persisted case record.

This prototype does **not** claim confidential computing, differential privacy,
formal non-interference, production security, clinical safety, or physical
hospital isolation.

The fixtures contain hidden expected typed values so the worker extraction can
be checked exactly. This makes the demo a reliable synthetic evaluation
harness, not a claim of a general production document extractor.

## Public release

The repository contains no API keys. Flower SuperGrid provides model access for
an AgentApp run; event or personal credentials must remain in the environment.
Run `scripts/verify.sh` before publishing.

License: Apache-2.0. See [ATTRIBUTION.md](ATTRIBUTION.md).
