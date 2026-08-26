# Demo claim register

## Safe claims

- Two dataset-scoped worker passes run inside one Flower AgentApp.
- The main SuperGrid demo provides logical input separation.
- Worker candidate quotes are validated locally and omitted from SiloReports.
- SiloSafe does not automatically forward loaded fixture records or worker
  quotes to the final conversational model; ordinary user-written chat text is
  still sent.
- A deterministic gate produces `INCOMPLETE`, `HOLD`, or
  `READY_FOR_HUMAN_REVIEW`.
- The stored and code-emitted gate verdict is deterministic; the final prose is
  model-generated and must be checked against that verdict.
- A separate local Flower Framework deployment uses two containerized
  SuperNodes, separate ClientApp networks, separate read-only data mounts, and
  the same minimized report contract.
- The federated FAB contains no synthetic protocol fixtures.
- All included protocols and canaries are synthetic.
- The optional Jetson edge-silo path activates only when the main AgentApp
  receives `/run ... --edge-silo`, accepts only a controlled synthetic
  amendment, stores no OCR text in AgentApp state, and never applies it.
- The current Jetson handoff is not a third Flower SuperNode.

## Claims requiring saved runtime evidence

- The AgentApp ran successfully on SuperGrid.
- A follow-up reused the saved CaseReport without rerunning workers.
- The exact current container build received two distinct SuperNode replies.
- Event sponsor model endpoints ran inside the SuperNode path.
- The public Flower Hub app runs from its published app spec.
- A live Jetson capture produced the displayed edge receipt; claim this only
  after saving the matching hardware run evidence.

## Claims not to make

- The AgentApp workers are separate machines or hospital security domains.
- The system is privacy-preserving, secure, production-ready, or clinically safe.
- The final agent can never access raw data in every deployment configuration.
- The two-SuperNode proof is connected end-to-end to Flower Chat.
- Shared-host containers are separate organizations or hardware machines.
- SiloSafe approves a protocol or replaces clinical/research governance.
- The synthetic gold-checked extractor is a general production document parser.
- A valid OCR receipt proves that the printed amendment is authoritative or
  that the photographed source is genuine.
