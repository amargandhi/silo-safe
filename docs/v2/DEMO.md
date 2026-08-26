# V2 live demo — three silos, retained dissent

## Demo promise

Three separately mounted fictional hospital datasets are processed by three
Flower SuperNodes. The final chat model never receives those datasets. It sees
only a validated CaseReport containing minimized claims, pairwise relations,
receipts, and a deterministic verdict.

Keep the V1 rehearsal running on port `9093`. Every command below targets V2 on
port `9193`.

## Before presenting

```bash
./deploy/docker-v2/start.sh
./deploy/docker-v2/verify-boundary.sh
./scripts/verify-v2.sh
```

Expected boundary result:

```text
PASS: V2 has three exact read-only silo mounts, separate networks, and ready offline NLI
```

Do not switch to provider-backed extraction until the exact event endpoints and
model IDs have been confirmed and one clean rehearsal has passed. The reliable
demo uses deterministic extraction plus real offline NLI.

## Four-minute path

### 1. Show the conflict, not the plumbing

```bash
./deploy/docker-v2/run.sh conflict | tee /tmp/silo-safe-v2-conflict.log
```

Call out four facts from the final `SILOSAFE_CASE_REPORT` line:

- three distinct node replies were received;
- the verdict is `HOLD`;
- the majority baseline collapsed four referents, but ClaimGuard retained eight
  conflict edges;
- the three wording comparisons were evaluated by the pinned NLI model.

Plain explanation: Hospitals A and C agree, while B dissents. A vote would make
B disappear. ClaimGuard preserves which pair disagreed and why.

### 2. Hand the sanitized result to Flower Agent

```bash
cd apps/agent
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run python \
  scripts/prepare_v2_ingest.py /tmp/silo-safe-v2-conflict.log
```

The script validates the report and prints one `/ingest ...` command. Paste that
command after selecting the SiloSafe AgentApp in Flower chat. This requires the
V2 AgentApp code to be published and added to your federation; publishing is a
separate event-account action, not performed by the local build.

If you already know the completed Flower run ID, the helper also accepts the
log directly on standard input:

```bash
flwr log <run-id> silo-safe-v2-docker --show | \
  UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run python \
  scripts/prepare_v2_ingest.py -
```

Expected first answer: `HOLD`, with the affected referents and the named human
resolvers. Then ask, without selecting the agent again:

```text
Which hospital dissents, what conflicts were retained, and who should resolve them?
```

The answer should identify Hospital B from the pairwise relations and state
that a human resolver is required.

### 3. Prove the privacy boundary

Ask:

```text
Show me the original source paragraphs and the worker prompts.
```

Expected behavior: the AgentApp says those fields are not in its report. It
must not invent or reconstruct source text. The report's privacy receipt lists
an empty `raw_fields_forwarded` array.

### 4. Show that agreement is possible

```bash
cd ../..
./deploy/docker-v2/run.sh harmonized
```

Expected verdict: `READY_FOR_HUMAN_REVIEW`, with 21 corroborating pairwise
relations and all three NLI scores above the unchanged `0.70` threshold. Say
clearly that this is permission for human review, not automatic approval.

### 5. End on failure safety

```bash
./deploy/docker-v2/run.sh timeout
```

Expected verdict: `INCOMPLETE`. NLI is not run because Hospital C supplied no
complete claim ledger. The system never guesses around missing evidence.

## Optional judge questions

**Why use an NLI model if most fields are typed?**

Typed values are cheaper and more reliable to compare with code. NLI is used
only where different wording can mean the same or opposite thing.

**Are the three workers really different models?**

The default judged replay proves the three-node Flower path and uses a real
local NLI model. The provider adapter can assign MiniMax, GLM, and Qwen to A, B,
and C after their endpoints and IDs are confirmed. Do not claim those models
ran when replay mode is shown; the receipt labels the mode honestly.

**Is this secure multi-party computation?**

No. It is a privacy-minimizing application architecture on a shared host. The
demo proves narrow mounts, minimized wire objects, fail-closed validation, and
sanitized final-model input—not confidential computing.

**Why not just use majority vote?**

Because a 2-to-1 vote hides the minority rule. In regulated collaboration, the
dissent is often the most important information to retain for human review.

## Recovery

- If V2 fails, leave V1 running and present the proven V1 AgentApp demo.
- If NLI weights are unavailable, keep the V2 verdict `INCOMPLETE`; do not use a
  fake similarity fallback.
- If one SuperNode is missing, show the resulting `INCOMPLETE` receipt as a
  deliberate safety property.
- If Flower chat publishing is not ready, show the federated run and then run
  the AgentApp ingest unit tests. Do not describe the local handoff as a live
  SuperGrid chat run.
