# Optional Jetson OCR intake

This add-on lets the existing SiloSafe AgentApp receive one reduced OCR event
from the Jetson bridge. It is deliberately outside the default demo path.
See `MERGE.md` for the intentionally small integration surface.

The add-on:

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

Expected log records:

- `SILOSAFE_EDGE_RECEIPT=...PROPOSED_FOR_REVIEW...`
- `SILOSAFE_CASE_REPORT=...HOLD...`
- `SILOSAFE_EDGE_CASE_LINK=...NOT_APPLIED...`

If confidence is low, the first record is `INCOMPLETE`, no dataset-scoped
worker runs, and the system asks for a rescan or human comparison.
