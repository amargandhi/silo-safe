# V2 observed runtime evidence

Observed locally on 26 August 2026. The canonical deployment used Flower
1.35.0 with one SuperLink, three SuperNodes, one ServerApp SuperExec, and three
ClientApp SuperExecs. V1 remained running separately during these checks.

The V2 federated FAB installed by the runs was
`amargandhi.silo-safe-federated-v2.0.2.0.c61d13d9`. After the final AgentApp
handoff documentation was added, the AgentApp FAB built as
`amargandhi.silo-safe.0.1.0.0ad6d41e`.

## Runtime boundary

- 8 V2 containers were running under `silo-safe-v2-*` names;
- the V2 SuperLink was bound to `127.0.0.1:9193`;
- each ClientApp container had exactly one applicable hospital directory mounted
  at `/data:ro`;
- node A, B, and C used separate networks;
- the NLI preflight passed with container networking disabled;
- all 6 V1 `silo-safe-*` containers remained running on `127.0.0.1:9093`.

Boundary audit result:

```text
PASS: V2 has three exact read-only silo mounts, separate networks, and ready offline NLI
```

## Completed Flower runs

| Scenario | Run ID | Replies | Verdict | Key evidence | Report hash |
| --- | ---: | ---: | --- | --- | --- |
| conflict | `3117519666878572341` | 3 | `HOLD` | 21 relations; 8 conflicts; baseline collapsed 4 referents | `sha256:58bbf5b92f3098e9af353d9ace472490a6880c743ef71bb60754c26244c83373` |
| harmonized, final | `17379476914099942204` | 3 | `READY_FOR_HUMAN_REVIEW` | 21 corroborations; all 3 NLI pairs passed | `sha256:5aca0f0605b5a293ceb860e749dc15bf2e1fb0ec2754ee1c5e408aee4d82ed81` |
| declared timeout | `18106472421749930447` | 3 | `INCOMPLETE` | C reported timeout; NLI not run | `sha256:49fd9e15ab8c20d4f411d126d19d4d46c62b19ef5f3deaa9752390adeb8b7cbb` |
| missing ClientApp C | `10709443294414902620` | 2 | `INCOMPLETE` | one required SuperNode reply absent; NLI not run | `sha256:b6025ed9b9226cef9d3156b79ce5f9b1dbe755063423688ded2ae911052f7e71` |

All four run IDs were independently visible from the V2 SuperLink after the
deployment was restored to its full eight-container topology.

After V2 was rebased onto the latest public V1 `main`, the eight V2 containers
were recreated to refresh their read-only bind mounts and the exact release
tree completed another conflict run:

| Scenario | Run ID | Replies | Verdict | FAB | Report hash |
| --- | ---: | ---: | --- | --- | --- |
| release conflict rerun | `8579422085319613284` | 3 | `HOLD` | `c61d13d9` | `sha256:db5e850005434d3335a9f928cf986e2890d46dafaa2509d1dd92fca74055516b` |

The boundary audit passed again immediately before this run. The hash differs
from the earlier conflict report because the federated receipt contains the new
runtime node identifiers; the typed findings and NLI scores are unchanged.

## Real NLI evidence

Model: `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`

Pinned revision: `6f5cf0a2b59cabb106aca4c287eed12e357e90eb`

Policy threshold: `0.70`

Conflict case:

| Pair | Label | Score |
| --- | --- | ---: |
| A/B | contradiction | `0.998863935470581` |
| A/C | entailment | `0.9923571348190308` |
| B/C | contradiction | `0.9982649683952332` |

Final harmonized case:

| Pair | Label | Score |
| --- | --- | ---: |
| A/B | entailment | `0.9860072135925293` |
| A/C | entailment | `0.9301953911781311` |
| B/C | entailment | `0.9563551545143127` |

An earlier harmonized rehearsal, run `6725550262204738251`, correctly returned
`HOLD` because the A/B entailment score was only `0.5877235531806946`. The
threshold was not weakened. The synthetic wording was made unambiguous and the
full scenario was rerun, producing the final scores above. This failed rehearsal
is retained as evidence that low-confidence language actually fails closed.

## Majority baseline evidence

In the conflict case, Hospitals A and C agreed and Hospital B dissented on:

- monitoring interval;
- anticoagulant policy;
- escalation authority;
- escalation procedure.

The baseline selected the majority values and recorded four discarded distinct
values. ClaimGuard retained eight explicit conflict edges, so the human can see
who disagrees rather than receiving a deceptively clean consensus.

## Privacy and failure evidence

- The conflict and harmonized reports withheld 21 node-local evidence items.
- `raw_fields_forwarded` was empty.
- Raw quotes and synthetic canaries were absent from the wire report, NLI
  receipt, final CaseReport, and AgentApp model input tests.
- The timeout report withheld the 14 available A/B evidence items and did not
  invoke NLI over an incomplete council.
- The missing-C run returned `INCOMPLETE` after two distinct replies; it did not
  silently treat two nodes as a complete council.

## What remains unverified

Provider-backed worker extraction has not been claimed as a live pass. The
adapter is implemented, but the exact event endpoint URLs and provider model
identifiers for MiniMax, GLM, and Qwen must be confirmed before a model-mode
rehearsal. No provider key or endpoint is committed.

The `/ingest` AgentApp handoff passed unit and contract tests with a real-shaped
V2 report and later completed a direct SuperGrid run. Publishing the app to
Flower Hub and exercising a same-series Flower chat remain separate actions.

The exact completed conflict log from run `3117519666878572341` was also piped
through `prepare_v2_ingest.py` and then through the AgentApp's production
`ingest_payload_from_input` validator. It round-tripped to:

```text
HOLD sha256:58bbf5b92f3098e9af353d9ace472490a6880c743ef71bb60754c26244c83373
```

This proves the local Flower-to-AgentApp serialization and validation seam.

## Jetson-to-V2 handoff evidence

The real completed conflict log was combined with the repository's controlled
Jetson sample event using the same temporary run-config helper used by V1. The
V2 parser, receipt validator, and three-silo proposal linker returned:

```text
HOLD True PROPOSED_FOR_REVIEW NOT_APPLIED ['hospital-a', 'hospital-c'] True
```

The values mean: the report stayed `HOLD`; Jetson activation was explicit; the
receipt passed; the amendment was not applied; it would align Hospital B with A
and C; and the case verdict remained unchanged. AgentApp tests also prove that a
receipt without `--edge-silo` is rejected and a requested but missing or
low-confidence receipt fails `INCOMPLETE`.

This is adapter and replay evidence. A physical Jetson camera/OCR run was not
observed during this V2 check and must not be claimed until a fresh device event
is produced.

### Direct SuperGrid replay pass

The exact release AgentApp then ran this prepared V2-plus-Jetson replay on
SuperGrid in federation `@amargandhi/workspace`:

- SuperGrid run: `5393333618960033886`;
- Agent FAB: `amargandhi.silo-safe.0.1.0.0ad6d41e`;
- V2 source report: release run `8579422085319613284`;
- source report hash:
  `sha256:db5e850005434d3335a9f928cf986e2890d46dafaa2509d1dd92fca74055516b`;
- edge receipt: `PROPOSED_FOR_REVIEW`;
- proposal link: `NOT_APPLIED`;
- matching silos: Hospital A and Hospital C;
- case verdict: `HOLD`, unchanged.

The SuperGrid log emitted the sanitized edge receipt, the three-silo proposal
link, and `SILOSAFE_V2_INGESTED_REPORT` with the same report hash. This verifies
the direct cloud AgentApp handoff. It remains a sample-event replay, not a
physical Jetson observation, and it is not evidence of a published same-series
Flower chat.
