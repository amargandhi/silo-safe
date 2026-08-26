# Optional Jetson OCR intake

This add-on lets the existing SiloSafe AgentApp receive one reduced OCR event
from the Jetson bridge. It works with the retained V1 `/run` path and the V2
three-SuperNode `/ingest` handoff. It is deliberately outside the default demo
path and activates only when the AgentApp input explicitly ends in
`--edge-silo`. A supplied receipt cannot activate the add-on by itself. See
`MERGE.md` for the intentionally small integration surface.

The add-on:

- cannot activate from a supplied receipt alone; the main AgentApp request must
  include `--edge-silo`;
- accepts only the controlled synthetic amendment format in `PRINT_CARD.txt`;
- requires confidence of at least 85, no low-confidence words, a verified
  device clock, and `image_transmitted: false`;
- stores only a text hash and typed proposed value, never the OCR text;
- stops before the SiloSafe workers when intake is incomplete;
- never applies the proposal or changes the deterministic CaseReport verdict.

## Prepare a run

From `apps/agent`, convert a Jetson bridge `event.json` into a temporary Flower
run configuration:

```bash
uv run python scripts/prepare_edge_run.py \
  ../../addons/jetson-ocr/sample_event.json \
  /tmp/silosafe-edge.toml --force

uv run flwr run . supergrid \
  --run-config /tmp/silosafe-edge.toml --stream
```

For a live card, replace `sample_event.json` with the latest event file written
by the Jetson OCR bridge. Use the sample only as a clearly labelled replay.

The current handoff is a prepared run configuration. It proves explicit
main-agent activation and receipt validation, but it does not claim the Jetson
is already registered as a third Flower SuperNode.

Expected log records:

- `SILOSAFE_EDGE_RECEIPT=...PROPOSED_FOR_REVIEW...`
- `SILOSAFE_CASE_REPORT=...HOLD...`
- `SILOSAFE_EDGE_CASE_LINK=...NOT_APPLIED...`

If confidence is low, the first record is `INCOMPLETE`, no dataset-scoped
worker runs, and the system asks for a rescan or human comparison.

## Prepare a V2 run

First save a completed V2 conflict run:

```bash
cd ../..
./deploy/docker-v2/run.sh conflict | tee /tmp/silosafe-v2-conflict.log
```

Then combine that validated report with the reduced Jetson event:

```bash
cd apps/agent
uv run python scripts/prepare_edge_run.py \
  ../../addons/jetson-ocr/sample_event.json \
  /tmp/silosafe-v2-jetson.toml \
  --v2-log /tmp/silosafe-v2-conflict.log --force

uv run flwr run . supergrid \
  --run-config /tmp/silosafe-v2-jetson.toml --stream
```

The helper creates an explicit `/ingest ... --edge-silo` request. V2 compares
the proposal with all three current silo values. For the prepared conflict
case, the proposed four-hour Hospital B interval would align B with Hospitals A
and C, but its status remains `NOT_APPLIED` and `HOLD` remains unchanged.

Replace `sample_event.json` with the event produced by the live Jetson bridge
to test the camera path. The sample is replay evidence only; it is not evidence
that a physical Jetson or camera ran.
