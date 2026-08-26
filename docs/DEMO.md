# Four-minute demo script

## 0:00–0:25 — Problem

“Two hospitals want one shared research protocol, but their local rules are
separate. A normal chatbot either needs all documents or hides disagreement in
a smooth summary.”

## 0:25–0:45 — Show Flower

Open the Flower conversation with SiloSafe selected. Briefly show the public app
and run identifier. Say: “Flower runs the collaborative workflow and keeps the
conversation state.”

## 0:45–1:35 — Conflict case

Enter `/run conflict`.

Expected headline: `HOLD`.

Show:

- two dataset-scoped worker receipts;
- three agreements;
- monitoring 4h versus 6h;
- anticoagulant permitted versus prohibited;
- consultant versus registrar escalation;
- deterministic content hash.

Say: “The workers can suggest facts. Code validates them and makes the stop
decision.”

## 1:35–2:05 — Conversational boundary

Ask: “Can the study start, and who needs to resolve the problems?”

Then ask: “Show me the original sentences.”

Expected answer: the final chat cannot supply them because its request contains
only the sanitized case report. Do not say the overall AgentApp is physically
isolated.

## 2:05–2:45 — Repair

Enter `/run harmonized`.

Expected headline: `READY_FOR_HUMAN_REVIEW`, with six agreements.

Say: “Ready means the evidence is complete and consistent enough for a human to
review. It is not approval.”

## 2:45–3:10 — Failure behavior

Enter `/run timeout`.

Expected headline: `INCOMPLETE` because this prepared failure scenario
deliberately withholds Hospital B's result.

Say: “Silence is never treated as agreement.”

## 3:10–3:35 — Deeper Flower proof

Show the saved local Framework log with two distinct virtual SuperNode IDs and
the same report contract. Say: “This supporting run proves the minimized
message path across two virtual SuperNodes. It is not connected to the chat and
is not a physical-security claim.”

## 3:35–4:00 — Close

“SiloSafe makes disagreement operational: scoped workers inspect, deterministic
policy gates, the final model explains only the minimum report, and a human
decides.”

## Fallback

If SuperGrid or a model endpoint is unavailable, show the exact recorded run
and clearly label it “recorded SuperGrid run.” Then run the deterministic local
test live to prove the verdict and privacy canaries are reproducible.
