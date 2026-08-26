# Live-test V2 now

## What already works

- V1 and V2 run at the same time without sharing container names or ports.
- V2 receives three separate Flower SuperNode replies.
- Conflict, agreement, declared-timeout, and missing-node cases have completed.
- ClaimGuard keeps the minority disagreement that majority vote hides.
- The pinned offline NLI model has produced real entailment and contradiction
  scores inside the V2 container.
- A completed Flower report round-trips through the AgentApp `/ingest` validator.
- The Jetson sample event becomes a sanitized `NOT_APPLIED` proposal linked to
  all three V2 silo values without changing `HOLD`.

## Test the local three-node result

From the repository root:

```bash
./deploy/docker-v2/start.sh
./deploy/docker-v2/verify-boundary.sh
./deploy/docker-v2/run.sh conflict
```

Expected result: `HOLD`, three replies, eight retained conflict edges, and three
NLI comparisons.

Then run:

```bash
./deploy/docker-v2/run.sh harmonized
./deploy/docker-v2/run.sh timeout
```

Expected results:

- `harmonized` → `READY_FOR_HUMAN_REVIEW`;
- `timeout` → `INCOMPLETE` without running NLI.

## Test the AgentApp handoff

Save a fresh conflict run:

```bash
./deploy/docker-v2/run.sh conflict | tee /tmp/silosafe-v2-conflict.log
```

Create the ingest command:

```bash
cd apps/agent
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run python \
  scripts/prepare_v2_ingest.py /tmp/silosafe-v2-conflict.log
```

The printed `/ingest ...` command is what the revised AgentApp accepts. For a
live Flower model response, your Flower account must be logged in and the
revised AgentApp must be available to the selected federation.

## Test V2 with the Jetson replay

From `apps/agent`:

```bash
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run python \
  scripts/prepare_edge_run.py \
  ../../addons/jetson-ocr/sample_event.json \
  /tmp/silosafe-v2-jetson.toml \
  --v2-log /tmp/silosafe-v2-conflict.log --force
```

Expected preparation result:

```text
"edge_status": "PROPOSED_FOR_REVIEW"
"mode": "v2-ingest"
```

If SuperGrid access is ready, run:

```bash
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run flwr run . supergrid \
  --run-config /tmp/silosafe-v2-jetson.toml --stream
```

Expected records include:

- `SILOSAFE_EDGE_RECEIPT=...PROPOSED_FOR_REVIEW...`;
- `SILOSAFE_EDGE_CASE_LINK=...NOT_APPLIED...`;
- `SILOSAFE_V2_INGESTED_REPORT=sha256:...`.

The four-hour Hospital B proposal should report that it would match Hospitals A
and C, while the authoritative verdict remains `HOLD`.

For the physical Jetson, replace `sample_event.json` with the latest reduced
`event.json` produced by your OCR bridge. The contract requires the exact fields
shown in the sample, confidence of at least 85, no low-confidence words, a
verified device clock, and `image_transmitted: false`.

## What you still need to do

1. Log in to Flower from `apps/agent` if `flwr run . supergrid` asks you to.
2. Publish or otherwise select the revised AgentApp in the hackathon federation
   before attempting conversational follow-up questions.
3. Ask the Flower team for the exact MiniMax, GLM, and Qwen endpoint URLs and
   model identifiers before enabling provider-backed worker extraction.
4. Put any required provider keys in ignored read-only key files—never in Git.
5. For a real hardware claim, start the Jetson OCR bridge, scan `PRINT_CARD.txt`,
   and supply its newly produced event file. Until then, call this a replay.

## Reliable fallback

If SuperGrid, provider endpoints, or the physical Jetson are unavailable, show:

1. the local three-SuperNode conflict run;
2. the real offline NLI receipt;
3. the Jetson sample replay clearly labelled as replay;
4. V1, which remains separate and runnable on port `9093`.
