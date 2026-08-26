# SiloSafe AgentApp

SiloSafe compares minimized claims from two fictional hospital protocols. Run
`/run conflict`, `/run harmonized`, or `/run timeout`, then ask follow-up
questions in the same Flower conversation.

V2 adds `/ingest <base64url-case-report>`. It accepts only a bounded, strictly
validated three-node ClaimGuard CaseReport produced by `apps/federated-v2`.
The report's content hash, policy, NLI receipt, and federated receipt are checked
before it is stored. Existing `/run conflict|harmonized|timeout` behavior remains
available as the stable V1 path.

Two dataset-scoped worker passes receive different inputs. Their transient
quotes are checked locally and converted to opaque evidence tokens.
Deterministic code—not a model—returns and logs `INCOMPLETE`, `HOLD`, or
`READY_FOR_HUMAN_REVIEW`. Only the sanitized `CaseReport` is supplied to the
final conversational model. The final prose is model-generated, but it cannot
change the stored, code-emitted gate result.

## Run

```bash
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv sync --python 3.12 --extra dev
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run pytest
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr build
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr run . supergrid \
  --run-config 'agent.input="/run conflict"' --stream
```

The model can be overridden with `agent.model="provider/model"`. No API key is
stored in this project; SuperGrid provides model access for an entitled account.

The command above is a single-turn smoke test. For same-series follow-ups after
publishing and adding the app to a federation, start `uv run flwr chat`, choose
the federation with `/federation @amargandhi/workspace`, then send
`@amargandhi/silo-safe /run conflict`. Subsequent questions reuse that series
when sent without selecting the agent again.

## V2 handoff

Save a V2 federated run log, then prepare the validated chat command:

```bash
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run python \
  scripts/prepare_v2_ingest.py /tmp/silo-safe-v2-conflict.log
```

The script prints one `/ingest ...` command. In Flower chat, send it after
selecting the revised SiloSafe AgentApp. Follow-up questions reuse the stored
sanitized report and do not rerun any SuperNode worker or the NLI model. Invalid,
oversized, extra-field, wrong-policy, and bad-hash payloads are rejected.

To include the optional Jetson OCR proposal, prepare the run configuration with
`scripts/prepare_edge_run.py --v2-log <saved-log>`. The helper adds the required
`--edge-silo` activation flag. A receipt without that explicit flag is rejected;
a requested but missing or low-confidence receipt returns `INCOMPLETE`.

## Honest boundary

The workers are logically input-scoped inside one AgentApp, not physically
isolated machines. SiloSafe sends loaded fixture text only to the applicable
worker request; it does not automatically forward those fixture records or
worker quotes to the final model or save them in its case report. Ordinary
user-written chat text is still sent to the final model. Synthetic canary tests
verify the fixture boundary.

This prototype is decision support using fictional data. It does not claim
production security, confidential computing, clinical safety, or protocol
approval. A final `READY_FOR_HUMAN_REVIEW` still requires a human decision. The
fixtures include hidden expected typed values for exact synthetic evaluation;
this is not a general production extractor.

## Attribution

The deterministic relation and disclosure design was informed by the earlier
teammate prototype ClaimGuard, with permission. SiloSafe is a new implementation
with typed contracts, strict validation, synthetic fixtures, and Flower
integration. Public source: https://github.com/amargandhi/silo-safe
