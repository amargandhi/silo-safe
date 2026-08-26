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
- A separate local Flower Framework proof uses two virtual SuperNodes and the
  same minimized report contract.
- All included protocols and canaries are synthetic.

## Claims requiring saved runtime evidence

- The AgentApp ran successfully on SuperGrid.
- A follow-up reused the saved CaseReport without rerunning workers.
- The local Framework proof received two distinct SuperNode replies.
- The public Flower Hub app runs from its published app spec.

## Claims not to make

- The AgentApp workers are separate machines or hospital security domains.
- The system is privacy-preserving, secure, production-ready, or clinically safe.
- The final agent can never access raw data in every deployment configuration.
- The two-SuperNode proof is connected end-to-end to Flower Chat.
- SiloSafe approves a protocol or replaces clinical/research governance.
- The synthetic gold-checked extractor is a general production document parser.
