# SiloSafe technical implementation plan

Status: Track 1 primary vertical slice and shared-host container extension are
implemented and runtime-tested. Hub publication and same-series chat rehearsal
remain `HOLD` gates.

## 1. Goal in simple words

Two organizations each have rules they cannot simply paste into a shared chat.
Each gets a worker that reads only its assigned rules. The workers send small,
typed fact cards to deterministic comparison code. A final chat explains the
comparison but never receives the original rule sentences.

The important idea is not that an LLM votes. It is that code controls what is
allowed to cross each boundary and code—not an LLM—decides when disagreement or
missing evidence must stop the workflow.

## 2. Locked product contract

- Project: **SiloSafe — Private Agreement Council**.
- Track: **Track 1 — Flower Agent Harness**. The AgentApp/SuperGrid/Hub path is
  the judged artifact; containerized SuperNodes are supporting evidence.
- User: a human coordinator reconciling rules held by two teams.
- Data: fictional hospital protocols only.
- Primary verdicts: `INCOMPLETE`, `HOLD`, `READY_FOR_HUMAN_REVIEW`.
- Final authority: a human. `READY_FOR_HUMAN_REVIEW` is not approval.
- Primary runtime: one Flower `AgentApp` on SuperGrid.
- Supporting runtime: a separate Flower `ServerApp`/`ClientApp` project with
  two virtual SuperNodes.
- Public outputs: one GitHub repository; the AgentApp is the intended Flower
  Hub app `@amargandhi/silo-safe` after release review.

## 3. Repository shape

```text
silo-safe/
  apps/
    agent/                    primary judged AgentApp FAB
      silo_safe_agent/
        agent_app.py          orchestration and persisted conversation state
        contracts.py          strict Claim and SiloReport contract
        extract.py            worker request and local quote validation
        fixtures.py           dataset-scoped fixture loader
        gate.py               deterministic comparison and CaseReport
        fixtures/*.json       six small synthetic test fixtures
      tests/                  contract, gate, privacy, and flow tests
    federated/                separate supporting Framework FAB
      silo_safe_federated/
        client_app.py         one node-local report producer
        server_app.py         two-reply collector and deterministic gate
        contracts.py          byte-identical contract copy
        gate.py               byte-identical policy copy
      tests/                  message-flow and parity tests
  docs/                       plan, claims, and demo script
  demo-data/                  separate A/B synthetic node mounts; not in FAB
  deploy/docker/              six-container Flower 1.35 deployment
  scripts/verify.sh           full local release gate
```

A Flower App Bundle can contain the AgentApp shape or the ServerApp/ClientApp
shape, not both. Keeping two self-contained projects is deliberate.

## 4. Primary AgentApp flow

### New analysis

1. The human enters `/run conflict`, `/run harmonized`, or `/run timeout`.
2. The AgentApp loads Hospital A's fixture and creates one private worker model
   call containing only Hospital A records.
3. It checks every candidate value, type, unit, and exact quote against the
   local fixture. Code assigns the silo ID, claim ID, evidence token, and policy.
4. It deletes the quote from the public report.
5. It repeats the same process for Hospital B, except the timeout scenario
   intentionally produces an unavailable receipt.
6. The deterministic gate checks identity, status, completeness, duplicates,
   controlled referents, types, units, and value relations.
7. It saves only a sanitized `CaseReport` under
   `context.state.config_records["silo-safe-case"]`.
8. The final model receives the human command and the sanitized report. Its
   instructions require it to begin with the stored, content-hashed,
   code-emitted verdict; its explanatory prose remains model-generated and must
   be checked against that verdict.

### Follow-up question

1. The human asks a normal question in the same Flower conversation.
2. The AgentApp loads the saved `CaseReport`.
3. It makes no worker calls and does not reload raw fixtures.
4. The final model answers only from that report.

The worker calls temporarily rewind Flower's `items` record after completion so
raw worker requests and drafts are not retained as conversational history.

## 5. Contracts and trust boundaries

### Transient worker candidate

This exists only inside the dataset-scoped extraction step:

```json
{
  "referent": "monitoring_interval",
  "quote": "Record vital signs every 4 hours.",
  "value": 240,
  "value_type": "duration",
  "unit": "minutes",
  "confidence": 0.99
}
```

The quote must exactly match a local record. It is converted to an opaque hash
token and discarded.

### Public `Claim`

```json
{
  "claim_id": "cl_hospital-a_...",
  "referent": "monitoring_interval",
  "value": 240,
  "value_type": "duration",
  "unit": "minutes",
  "evidence_token": "ev_...",
  "confidence": 0.99
}
```

No quote, document body, local path, user identity, or credential is permitted.
Exact field checks reject extra fields.

### `SiloReport`

Contains schema and case IDs, code-bound silo ID, status, claims, coverage,
source count, extraction mode, and sanitized errors. The parser rejects
oversized JSON, unknown referents, duplicate coverage, duplicate claims, string
booleans, invalid IDs, invalid units, and unexpected fields.

### `CaseReport`

Contains the deterministic verdict, agreements and issues, minimized silo
receipts, privacy receipt, limitations, policy version, and deterministic
content hash for reproducibility. The hash is not an authenticity mechanism.
It contains values and opaque evidence tokens but no raw source text.

## 6. Verdict state machine

```text
missing/timeout/malformed/wrong case/coverage gap
                         -> INCOMPLETE

two complete reports + conflict/type mismatch/unit mismatch
                         -> HOLD

two complete reports + every required value agrees
                         -> READY_FOR_HUMAN_REVIEW
```

No prompt or final-model response can change this state. A model failure may
make a worker unavailable, which moves the system to `INCOMPLETE`; it cannot
move it toward readiness.

## 7. Prepared evaluation data

Each case has six controlled referents:

| Referent | Hospital A | Conflict B | Harmonized B | Policy |
|---|---:|---:|---:|---|
| Monitoring interval | 240 min | 360 min | 240 min | critical |
| Stable anticoagulant allowed | true | false | true | critical |
| Escalation authority | on-call consultant | duty registrar | on-call consultant | critical |
| Nurse ratio | 1:6 | 1:6 | 1:6 | required |
| Specimen storage | refrigerated | refrigerated | refrigerated | required |
| Consent window | 1,440 min | 1,440 min | 1,440 min | critical |

Expected outcomes:

- conflict: 3 agreements, 3 critical conflicts, `HOLD`;
- harmonized: 6 agreements, `READY_FOR_HUMAN_REVIEW`;
- timeout: a prepared failure fixture deliberately withholds Hospital B's
  result, producing `INCOMPLETE`.

## 8. Supporting containerized two-SuperNode proof

1. The ServerApp discovers up to two containerized SuperNodes.
2. It sends the same `query.extract` instruction to each node.
3. Each node declares a matching `partition-id` and `silo-id`.
4. Each ClientApp execution container joins its own network and mounts only its
   fictional hospital directory read-only.
5. Each ClientApp emits exactly one strict minimized `SiloReport` JSON payload.
6. Model mode calls a node-specific Open Responses endpoint; deterministic mode
   is explicit offline replay. Failures never silently switch modes.
7. The server rejects duplicate/unexpected reply nodes and invalid reports.
8. The same deterministic gate produces the `CaseReport`.
9. The log prints a single `SILOSAFE_CASE_REPORT=` line with distinct node IDs.

This demonstrates Flower's real Deployment Runtime message path and contract
reuse. Because all containers share one host and Docker daemon, it demonstrates
process, network, and mount separation—not physical or organizational isolation.

## 9. End-to-end validation ladder

### Gate A — code and contracts

- all unit tests pass;
- strict booleans reject `"false"`;
- model-controlled identity, criticality, and extra fields are rejected;
- missing, malformed, duplicate, type-mismatched, and timeout cases fail closed;
- the two runtimes use byte-identical contract and gate files;
- the same inputs produce the same report hash.

### Gate B — privacy canaries

- each fixture contains a unique synthetic raw canary;
- no canary or exact fixture quote appears in a SiloReport;
- no canary or exact fixture quote appears in the final model input;
- no canary or exact fixture quote appears in the persisted SiloSafe case state;
- Worker A's request does not contain Hospital B's records and vice versa.

### Gate C — Flower packaging

- both projects pass `flwr build` using Flower 1.35;
- inspect both FAB member lists;
- confirm that the Agent FAB contains only its declared synthetic harness data;
- confirm that the federated FAB contains no raw fixture or canary bytes;
- record FAB hashes.

### Gate D — local execution

- run all three AgentApp scenarios using mocked model end-to-end tests;
- run the federated app with exactly two virtual SuperNodes;
- verify two distinct reply IDs and the expected conflict verdict;
- kill/drop one reply and verify `INCOMPLETE` in the automated flow;
- repeat the happy path three times.

### Gate E — SuperGrid

- verify the signed-in Flower account and available federation;
- run the local AgentApp project on SuperGrid with `/run conflict`;
- save the run ID, terminal status, report hash, and logs;
- continue the same run series with a follow-up and verify workers do not rerun;
- repeat with harmonized and timeout cases;
- make a replay recording before the live demo.

### Gate F — public release

- scan tracked and Flower-upload-eligible files for secrets and private links;
- review README claims against observed evidence;
- create and push the public GitHub repository;
- publish the AgentApp to Flower Hub only after reviewing its upload set;
- open the public GitHub and Hub pages in a clean session;
- run the published Hub version once before calling it submission-ready.

## 10. Cut order if time is short

Never cut the primary conflict run, deterministic gate, canary tests, SuperGrid
evidence, README honesty, or backup replay.

Cut in this order:

1. a live federated simulation during the presentation (retain tests/logs);
2. extra styling or a custom web interface;
3. sponsor endpoint switching;
4. additional datasets or more than six referents;
5. any attempted production deployment across real hospital machines.

Flower Chat is the frontend. A custom dashboard would add failure surface
without improving the core judged proof.

## 11. Release stopping condition

The release status changes from `HOLD` to `SUBMISSION_READY` only when:

- both test suites and both builds pass from clean environments;
- the two-node simulation returns two distinct receipts;
- one real SuperGrid conflict run and one same-series follow-up succeed;
- the public-surface secret scan is clean;
- GitHub and Flower Hub URLs resolve to the intended code; and
- a four-minute live rehearsal plus recorded fallback both finish cleanly.
