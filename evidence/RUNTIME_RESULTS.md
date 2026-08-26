# Runtime evidence

Recorded on 2026-08-26. This ledger contains sanitized identifiers and outcomes,
not raw local logs. The source snapshot was built by Flower as Agent FAB
`ca9fb301` and federated FAB `7d459027`.

## SuperGrid AgentApp model-mode runs

All three runs used federation `@amargandhi/workspace`, the configured
`openai/gpt-5.6-sol` model, strict worker validation, and the same Agent FAB.

| Scenario | Run ID | Code-emitted verdict | Relations | Report content hash |
|---|---:|---|---|---|
| conflict | `16194729246882433430` | `HOLD` | 3 agreements, 3 critical conflicts | `sha256:7f86833d014689d287c38315a429bda05ed216aebd6c16ae83411b20af4ea6f7` |
| harmonized | `17414516012326777715` | `READY_FOR_HUMAN_REVIEW` | 6 agreements | `sha256:ee80679abc04f3cae720e8fcdf2a7c0bb14b025b62e15ba99ec572bec3c4c78f` |
| timeout | `917382963144462289` | `INCOMPLETE` | no comparison; Hospital B deliberately withheld | `sha256:8e3c05df540c37b4baa6027184c6bcdf33eaf9f0c302054a9ea54385ed05ae15` |

The conflict and harmonized runs each produced two complete model-extracted
SiloReports. The timeout run produced one complete model report and one injected
timeout receipt. Each runtime log emitted a sanitized `SILOSAFE_CASE_REPORT=`
record before the final model call.

## Local two-virtual-SuperNode run

| Scenario | Run ID | FAB | Distinct replies | Code-emitted verdict | Report content hash |
|---|---:|---|---:|---|---|
| conflict | `9687558847616541803` | `7d459027` | 2 | `HOLD` | `sha256:8eaadf7c61fb2f312e30b7cf2d33a7842718316dc6544777e86067b7cc0b313d` |

The two reply node IDs were `9697482772877954180` and
`13177595200982238865`. They were virtual SuperNodes on one host; this is not a
physical-isolation claim and this Framework app is not connected to the chat
AgentApp.

## Source verification

- AgentApp tests: 23 passed.
- Federated tests: 5 passed.
- Both Flower builds succeeded.
- The contract and deterministic gate sources were byte-identical across apps.
- The focused repository secret scan passed.

## Still requiring separate evidence

- a same-series follow-up in a persistent `flwr chat` session;
- the public Flower Hub app running from its published app spec;
- a timed four-minute rehearsal and fallback recording.

## Containerized two-SuperNode extension

Before the container extension was frozen, the rebuilt Agent FAB `d17979e0`
was also rerun on SuperGrid with `openai/gpt-5.6-sol` in model mode:

| Scenario | SuperGrid run ID | Verdict | Report content hash |
|---|---:|---|---|
| conflict | `17927476992775274552` | `HOLD` | `sha256:182c4ab34de5123c9be451d41c279faf66fd27c3d0b5d5bdbbc8cf1f202f5290` |
| harmonized | `15178609192053263594` | `READY_FOR_HUMAN_REVIEW` | `sha256:95c6f072031a940aab484d526c24672b0392363d510893527190b57a9487ce20` |
| timeout | `1949509601919768049` | `INCOMPLETE` | `sha256:90461f456681364818bc8669f740071f074382c10dccd788b6017ee188d8a5a4` |

All three runs completed in federation `@amargandhi/workspace`. The conflict
and harmonized runs each contained two complete model-extracted SiloReports;
the timeout run intentionally withheld Hospital B. These runs validate the
current Agent FAB, but they are separate from the Framework container path.

Recorded on 2026-08-26 from federated FAB
`33c1822c8fada0d802ea208c1af724cd767752b75b6b02a90183bd11b62dccb7`.
The deployment used Flower 1.35 with one SuperLink, two SuperNodes, separate
ClientApp execution containers, separate A/B Docker networks, and exact
read-only A/B data mounts. `deploy/docker/verify-boundary.sh` returned:

```text
PASS: ClientApps have exact read-only silo mounts and separate Docker networks
```

| Scenario | Run ID | Distinct replies | Verdict | Report content hash |
|---|---:|---:|---|---|
| conflict | `17854318917013513651` | 2 | `HOLD` | `sha256:c7114df0af02bfc7d6f1f4debb8a48c634ba37bdfe5aa6b8bab51dc2367214b9` |
| harmonized | `16660183532605798881` | 2 | `READY_FOR_HUMAN_REVIEW` | `sha256:d368718833a3c297739805e24a39edc03c19e61f55073215392ff086a340e62c` |
| timeout | `4022646551385182436` | 2 | `INCOMPLETE` | `sha256:9e808cf96714a319db63d34023ca5ca177b38d6a0a7ed728c5e50caa20b858f6` |

A separate failure-injection run stopped ClientApp B before running the
harmonized case. Run `18220545452511751052` completed after the bounded wait with
one distinct reply and `INCOMPLETE`, report hash
`sha256:caf74c3c1e648960235a7ca922840882076f809ebd3369c61a45d0448848f4dc`.
The clean six-container topology was restored afterward.

Persistent-state recovery was then verified with the same exact federated FAB.
Conflict run `16589372058570404765` completed with two distinct replies and
`HOLD`, report hash
`sha256:abc5c4fdb24fb0c77ce17cb5f4af545ba2996e2ed6db44511bd5f1cd29a6e52d`.
After stopping all six named containers, removing their three networks, and
starting the deployment again, `flwr list` still returned that run as
`finished:completed` with full FAB hash
`33c1822c8fada0d802ea208c1af724cd767752b75b6b02a90183bd11b62dccb7`.
The boundary verifier passed again after restart.

The exact federated FAB contains no `RAW_CANARY_` bytes or packaged protocol
fixtures. Its model adapter and fail-closed model-error path are covered by
tests, but no event sponsor endpoint has been claimed or recorded here. The
three container runs above intentionally used deterministic replay.

Current branch verification: 30 AgentApp tests and 11 federated tests passed;
both Flower builds, contract/gate parity, shell syntax, and the focused secret
scan passed. The current Agent FAB is `d17979e0`; these container runs are not a
replacement for the earlier real `gpt-5.6-sol` SuperGrid evidence.
