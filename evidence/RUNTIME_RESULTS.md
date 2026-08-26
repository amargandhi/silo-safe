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
