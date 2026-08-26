# SiloSafe V1 fallback demo and submission guide

Status: usable fallback, frozen at Git commit
`1a9c512ba8ec79cbd480af057c7c4d93a8091d0b` on branch
`codex/containerized-supernodes`.

This is the stable V1 runbook. Use it if V2 is incomplete or unreliable. Do
not modify V2 during a fallback rehearsal. The safest approach is to practise
V1 from a separate checkout made from the exact commit above.

## 1. What SiloSafe is, in simple words

Two fictional hospitals have separate protocol documents. Each hospital gets
its own worker, and each worker reads only that hospital's data. The workers do
not send the original sentences to the final assistant. They send small typed
fact cards such as:

- monitoring interval: 240 minutes;
- anticoagulants allowed: true;
- escalation authority: on-call consultant.

Deterministic code compares those fact cards and produces one of three results:

- `INCOMPLETE`: evidence is missing or invalid;
- `HOLD`: the evidence is complete but contains a critical disagreement;
- `READY_FOR_HUMAN_REVIEW`: the required facts agree and a human may review.

The final language model explains the result. It cannot change the result. A
human remains responsible for the decision.

The winning point is not simply that there are multiple agents. The important
point is that Flower coordinates the workers, code controls what crosses the
data boundary, missing evidence fails closed, and the final assistant sees only
the sanitized comparison report.

## 2. What is real and what is a demonstration

### Primary judged path

The primary path is one Flower `AgentApp` running on SuperGrid. It contains two
dataset-scoped worker passes and a final conversational explanation. This path
has logical input separation inside one AgentApp. Do not call those workers two
physical machines or two hospital security domains.

### Supporting technical proof

The repository also contains a Flower Framework deployment with:

- one SuperLink;
- two SuperNodes;
- one ServerApp execution container;
- two ClientApp execution containers;
- separate Hospital A and Hospital B Docker networks;
- separate read-only data mounts.

This is real process, mount, and network separation on one laptop. It is not
physical or organizational isolation, and it is not connected to the AgentApp
chat path.

### Optional Jetson extra silo

The Jetson path is optional. The default demonstration remains Hospital A plus
Hospital B. The main AgentApp activates the Jetson receipt path only for an
explicit command such as:

```text
/run conflict --edge-silo
```

The Jetson returns a reduced OCR receipt. The camera frame and OCR text are not
stored in the AgentApp state. The receipt is treated as an untrusted proposal
and never silently changes the case verdict.

In V1, the Jetson handoff uses a prepared Flower run configuration. Do not
claim that the Jetson is already registered as a third Flower SuperNode.

## 3. Frozen V1 evidence

### GitHub

- Repository: <https://github.com/amargandhi/silo-safe>
- Pull request: <https://github.com/amargandhi/silo-safe/pull/1>
- Release branch: `codex/containerized-supernodes`
- Frozen fallback commit: `1a9c512ba8ec79cbd480af057c7c4d93a8091d0b`
- Public `main` merge commit:
  `6516c87e9642ad45f5f9600d7fac171f71a806a3`

The pull request is merged, and V1 is available from the public `main` branch.
The frozen fallback commit above identifies the exact application snapshot used
for rehearsal even if later documentation or V2 commits are added.

### Exact Flower build

- AgentApp FAB: `68dd2ecc`
- Federated FAB: `33c1822c`
- AgentApp tests: 33 passed
- Federated tests: 11 passed
- Contract parity: passed
- Focused secret scan: passed

### Exact current SuperGrid fallback run

- Federation: `@amargandhi/workspace`
- Run ID: `10616088732418876239`
- Agent FAB: `68dd2ecc`
- Extraction mode: model
- Model: `openai/gpt-5.6-sol`
- Result: `HOLD`
- Report hash:
  `sha256:182c4ab34de5123c9be451d41c279faf66fd27c3d0b5d5bdbbc8cf1f202f5290`
- Observed content: three agreements and three critical conflicts

### Container evidence

The exact federated FAB has completed conflict, harmonized, timeout, and
missing-client runs. The boundary verifier passed, and a completed run survived
a full stop and restart of all six containers.

See `evidence/RUNTIME_RESULTS.md` for the recorded IDs and hashes.

## 4. Make a protected V1 practice checkout

Do this in a new terminal. It prevents V1 rehearsal commands from disturbing
the V2 working tree.

```bash
git clone --branch codex/containerized-supernodes --single-branch \
  https://github.com/amargandhi/silo-safe.git silo-safe-v1-demo
cd silo-safe-v1-demo
git checkout --detach 1a9c512ba8ec79cbd480af057c7c4d93a8091d0b
git status --short
```

Expected result: `git status --short` prints nothing.

Do not place Flower keys, sponsor keys, Slack messages, hospital data, or
personal credentials inside this checkout.

## 5. Equipment and account preflight

Complete this before the final rehearsal:

- laptop and charger;
- extension lead or power strip;
- stable browser session signed into the correct Flower account;
- access to federation `@amargandhi/workspace`;
- `uv` installed;
- Docker/Colima running for the supporting SuperNode proof;
- GitHub repository and pull request open in browser tabs;
- Flower Slack joined, including `#hackathon_cambridge_2026`;
- all temporary model keys stored outside Git and hidden during screen sharing;
- a local fallback recording available without internet access.

Quick checks:

```bash
uv --version
docker version
git rev-parse HEAD
```

The final command must print:

```text
1a9c512ba8ec79cbd480af057c7c4d93a8091d0b
```

## 6. Run the complete release gate

From the V1 repository root:

```bash
./scripts/verify.sh
```

Expected final results:

```text
33 passed
11 passed
Successfully built ...68dd2ecc.fab
Successfully built ...33c1822c.fab
PASS: tests, Flower builds, contract parity, and focused secret scan
```

If any result differs, do not improvise a fix immediately before presenting.
Use the already-recorded evidence or return to the known commit.

## 7. Test the two-SuperNode container proof

From the repository root:

```bash
./deploy/docker/start.sh
./deploy/docker/verify-boundary.sh
```

Required boundary result:

```text
PASS: ClientApps have exact read-only silo mounts and separate Docker networks
```

Run the three prepared states:

```bash
./deploy/docker/run.sh conflict
./deploy/docker/run.sh harmonized
./deploy/docker/run.sh timeout
```

Expected verdicts:

| Scenario | Expected verdict | Meaning |
|---|---|---|
| `conflict` | `HOLD` | Three critical disagreements were found. |
| `harmonized` | `READY_FOR_HUMAN_REVIEW` | Six required facts agree; a human must still decide. |
| `timeout` | `INCOMPLETE` | Missing evidence is not treated as agreement. |

After practice:

```bash
./deploy/docker/stop.sh
```

The stop script leaves the named evidence volume intact so completed run
records survive the next start.

## 8. Test the AgentApp on SuperGrid without Flower Hub

Flower Hub publication is not required for this test. A local AgentApp project
can be built and submitted directly to SuperGrid.

```bash
cd apps/agent
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run --frozen --python 3.12 \
  flwr run . supergrid \
  --federation @amargandhi/workspace \
  --run-config 'agent.input="/run conflict"' \
  --stream
```

Check for all of the following:

- the installed FAB suffix is `68dd2ecc`;
- `SILOSAFE_CASE_REPORT=` appears;
- the verdict is `HOLD`;
- both silo receipts have status `ok`;
- both receipts say extraction mode `model`;
- no raw protocol sentence is printed in the CaseReport.

Record the new run ID. Inspect it later with:

```bash
UV_CACHE_DIR=/tmp/silo-safe-uv-cache uv run --frozen --python 3.12 \
  flwr list supergrid --run-id RUN_ID
```

## 9. Preferred full conversational test

This is the preferred judge-facing route, but it requires the AgentApp to be
published to Flower Hub and added to the selected federation.

1. Publish the reviewed `apps/agent` project to Flower Hub.
2. Add `@amargandhi/silo-safe` to `@amargandhi/workspace`.
3. Start Flower chat.
4. Select the federation.
5. Select SiloSafe once and run the conflict case.
6. Ask follow-up questions without selecting the agent again.

Example terminal chat sequence:

```text
/federation @amargandhi/workspace
@amargandhi/silo-safe /run conflict
Can the study start, and who must resolve the disagreements?
Show me the original protocol sentences.
```

Expected behavior:

- first response begins with `HOLD`;
- the answer names the three critical conflicts and human resolvers;
- the follow-up reuses the saved sanitized CaseReport;
- asking for original sentences produces a clear refusal because the final
  assistant was not given them;
- no worker should rerun during an ordinary follow-up.

Do not call this verified until one same-series conversation has been observed
and recorded.

## 10. Four-minute fallback presentation

The public event page says demonstrations run from 17:30 to 18:45 and are
followed by brief questions. It does not state an exact per-team time limit.
Use this four-minute version for practice, but confirm the actual time at the
opening session.

### 0:00-0:25 - Problem

Say:

> Two hospitals want one shared research protocol, but their local rules are
> separate. A normal chatbot either needs all the documents or can hide a
> disagreement inside a smooth summary.

Show the simple two-silo architecture.

### 0:25-0:45 - Why Flower

Say:

> Flower coordinates separate worker tasks and preserves the run state. Each
> worker sees only its assigned fictional protocol. Only a validated fact card
> crosses into the comparison stage.

Show the SuperGrid run or the published Flower conversation.

### 0:45-1:35 - Conflict

Run or reveal `/run conflict`.

Point to:

- `HOLD`;
- monitoring every four hours versus every six hours;
- anticoagulants permitted versus prohibited;
- consultant versus registrar escalation;
- three agreements;
- the deterministic report hash.

Say:

> Models propose facts, strict code validates them, and deterministic code
> decides whether the workflow must stop.

### 1:35-2:05 - Privacy boundary

If persistent chat is verified, ask:

```text
Show me the original protocol sentences.
```

Explain that the final assistant has the typed CaseReport, not the loaded
fixture records or worker quotations.

If persistent chat is not verified, show the privacy receipt and the passing
canary tests. Do not pretend that a scripted terminal run is a live follow-up.

### 2:05-2:40 - Repair

Show the saved or live harmonized result:

```text
READY_FOR_HUMAN_REVIEW
```

Say:

> Ready does not mean approved. It means the required evidence is complete and
> consistent enough for a human governance review.

### 2:40-3:05 - Failure

Show timeout or missing-client evidence:

```text
INCOMPLETE
```

Say:

> Silence is never treated as agreement. A missing worker causes an incomplete
> result, not a confident answer.

### 3:05-3:35 - Deeper Flower proof

Show the boundary-verifier result and a record with two distinct SuperNode IDs.

Say:

> This supporting deployment has two real SuperNode processes, separate
> ClientApp containers, separate networks and read-only data mounts. They share
> one laptop, so this proves deployment separation, not two real hospitals.

### 3:35-4:00 - Close

Say:

> SiloSafe makes disagreement operational. Scoped workers inspect, code limits
> disclosure, deterministic policy gates, the final model explains, and a human
> decides.

Stop. Do not add the Jetson bonus unless the core demonstration finished early
and the organiser permits extra time.

## 11. Optional Jetson extra-silo demonstration

Use only after the core path is reliable.

Prepare a run configuration from a live or clearly labelled replay event:

```bash
cd apps/agent
uv run python scripts/prepare_edge_run.py \
  ../../addons/jetson-ocr/sample_event.json \
  /tmp/silosafe-edge.toml --force
uv run flwr run . supergrid \
  --federation @amargandhi/workspace \
  --run-config /tmp/silosafe-edge.toml --stream
```

The generated request uses `/run conflict --edge-silo`.

Expected records:

- `SILOSAFE_EDGE_RECEIPT=...PROPOSED_FOR_REVIEW...`;
- `SILOSAFE_CASE_REPORT=...HOLD...`;
- `SILOSAFE_EDGE_CASE_LINK=...NOT_APPLIED...`.

Say:

> The main agent explicitly requested an optional edge silo. The Jetson kept
> the camera frame local and returned reduced evidence. SiloSafe treated it as
> an untrusted proposal and did not silently rewrite the protocol.

Use the phrase “optional edge silo path,” not “third Flower SuperNode.”

## 12. Failure and fallback ladder

| Failure | What to show | What to say |
|---|---|---|
| Flower Hub unavailable | Run the exact local project on SuperGrid. | “Hub is the distribution surface; SuperGrid is executing the local reviewed project.” |
| SuperGrid unavailable | Show recorded run `10616088732418876239`, then run the deterministic container proof. | “This is recorded cloud evidence followed by a live reproducible local proof.” |
| Model endpoint unavailable | Run deterministic container mode. | “This is explicitly labelled replay; the contract and verdict code are unchanged.” |
| One SuperNode fails | Show the recorded missing-client run or stop one client during rehearsal. | “Missing evidence produces INCOMPLETE.” |
| Docker unavailable | Show saved boundary output and run `./scripts/verify.sh`. | “The deployment proof was recorded; these tests reproduce its contracts and privacy canaries.” |
| Jetson unavailable | Skip it completely. | “The Jetson is optional and not part of the core claim.” |
| V2 breaks | Switch to the frozen V1 checkout. | “We are demonstrating the tested release candidate.” |

Never conceal a replay. Label it as recorded evidence.

## 13. Questions judges are likely to ask

### Why not put both documents into one model?

Because the point is controlled collaboration. Each worker sees only its own
input, and the final assistant receives typed minimized claims rather than both
documents.

### Are the two workers really on separate machines?

The primary AgentApp uses logical input separation. The supporting deployment
uses separate SuperNode and ClientApp processes, networks, and mounts on one
laptop. We do not claim two organizations or physical machines.

### Can the final model change HOLD to ready?

No. Deterministic code stores and emits the verdict before the explanatory
model runs. A model failure can make the result `INCOMPLETE`; it cannot promote
the result.

### Is this clinically safe?

No production or clinical-safety claim is made. The data are fictional. This is
a human-review decision-support prototype.

### Is the data private?

We make a narrow claim: the demo does not automatically forward loaded fixture
records or worker quotations into the final model input or saved CaseReport.
Canary tests verify that boundary. We do not claim confidential computing,
differential privacy, or formal non-interference.

### What is the Jetson doing?

It is an optional extra edge silo for paper-only evidence. It returns a reduced,
validated receipt. V1 does not claim that it is a third Flower SuperNode.

### Why Flower?

Flower supplies the AgentApp/SuperGrid execution path and the separate
SuperLink/SuperNode deployment path. The same minimized contract and gate can
be demonstrated in both forms.

## 14. Confirmed event rules

The supplied Luma event page confirms:

- event: Collaborative Agent Hackathon;
- date: Wednesday 26 August 2026;
- venue: Department of Computer Science and Technology, University of
  Cambridge;
- event time: 09:30-19:00;
- teams: two to four people;
- requirement: build an open-source agent or multi-agent system using Flower;
- central theme: safe collaboration of agent teams;
- expected outcome: a working prototype presented at the end of the event;
- permitted domains include healthcare;
- project demonstrations: 17:30-18:45, followed by brief questions;
- partners: ARM, AMD, and Amazon, with AMD identified as compute sponsor;
- multiple prizes, with a total prize pool stated as worth GBP 1,500.

The public event page does not define:

- a detailed scoring rubric;
- a repository-submission form;
- a video requirement;
- an exact per-team presentation length;
- a source-code deadline;
- whether Flower Hub publication is mandatory;
- the final on-day track names.

Ask the organisers for those details at check-in or in
`#hackathon_cambridge_2026`. Record the answer in the submission checklist.

## 15. Track choice

Use **Track 1** for V1 if the on-day briefing describes it as the Flower Agent
Harness or guided AgentApp build. SiloSafe's primary judged artifact is a
working `AgentApp` on SuperGrid. The containerized SuperNodes are supporting
technical evidence.

If the organisers use different track names on the day, describe the project
before selecting:

> A Flower AgentApp coordinating two scoped protocol workers, with deterministic
> safety gates and a separate two-SuperNode deployment proof.

Let the organisers map that description to the correct current track. Do not
select a track solely from an older label.

## 16. Submission package

Prepare these items even if the organisers ultimately request only a URL:

1. Team name and names of all two to four team members.
2. Project name: **SiloSafe - Private Agreement Council**.
3. Track: Track 1, subject to on-day confirmation.
4. Public GitHub URL.
5. Exact commit SHA used in the demonstration.
6. Flower Hub app URL and app spec, if published.
7. One-sentence problem statement.
8. Short description of the agent collaboration.
9. Short safety and human-supervision statement.
10. Technologies used: Flower AgentApp, SuperGrid, Flower Framework,
    SuperLink/SuperNodes, Python, Docker, and optional Jetson OCR.
11. Synthetic-data disclosure.
12. Known-limitations statement.
13. A two-minute fallback video link if the submission permits it.
14. Contact person for judge questions.

Suggested short description:

> SiloSafe uses Flower to coordinate dataset-scoped workers that compare
> fictional hospital protocols without sending their original sentences to the
> final assistant. Strict contracts and deterministic code produce INCOMPLETE,
> HOLD, or READY_FOR_HUMAN_REVIEW, while a human remains responsible for every
> decision.

Suggested safety statement:

> Missing, malformed, or conflicting evidence fails closed. The final language
> model explains a stored deterministic verdict but cannot change it. The demo
> uses synthetic data and makes no clinical-safety or production-security claim.

Suggested limitations statement:

> The primary AgentApp provides logical input separation. The supporting
> container deployment shares one laptop and is not a real hospital security
> boundary. The optional Jetson handoff is not yet a third Flower SuperNode.

## 17. Before submitting

- [ ] Confirm the official track name with the Flower team.
- [ ] Confirm the exact presentation time limit.
- [ ] Confirm where the repository/app links must be submitted.
- [ ] Submit the exact demonstrated SHA; V1 is merged through GitHub pull
      request 1 at public `main` commit `6516c87`.
- [ ] Confirm the public repository opens in a signed-out browser.
- [ ] Confirm README setup instructions work from a clean checkout.
- [ ] Confirm `./scripts/verify.sh` passes.
- [ ] Confirm Agent FAB `68dd2ecc` builds from the submitted commit.
- [ ] Confirm one exact SuperGrid run completes.
- [ ] Publish to Flower Hub if required or if using live persistent chat.
- [ ] Run the published Hub app once before demonstrating it.
- [ ] Confirm the app is added to the correct federation.
- [ ] Prove one same-series follow-up without worker reruns.
- [ ] Prove the raw-sentence request is refused.
- [ ] Confirm the container boundary verifier passes.
- [ ] Record a two-minute fallback video.
- [ ] Practise the four-minute script twice without editing code.
- [ ] Hide notifications, API keys, Slack tokens, and unrelated browser tabs.
- [ ] Keep the Jetson optional.

## 18. Definition of ready

V1 is technically usable now as a fallback through the exact SuperGrid run and
the deterministic container path.

Call it fully submission-ready only when:

- the organisers' actual submission route and time limit are confirmed;
- the exact submitted GitHub SHA is public;
- the chosen live route has been rehearsed twice;
- Flower Hub and same-series chat are verified if they are part of the live
  presentation; and
- the fallback video opens without network access.

Until those delivery checks are complete, architecture is `PASS` and final
submission status is `HOLD`.

## 19. Primary references

- Event page supplied as `Collaborative Agent Hackathon · Luma.pdf`.
- Flower: Run an AgentApp on SuperGrid:
  <https://flower.ai/docs/agent/how-to-guides/run-on-supergrid.html>
- Flower: Run with a local SuperLink:
  <https://flower.ai/docs/agent/how-to-guides/run-with-local-superlink.html>
- Flower: Explore and publish AgentApps on Flower Hub:
  <https://flower.ai/docs/agent/how-to-guides/use-flower-hub.html>
- GitHub pull request: <https://github.com/amargandhi/silo-safe/pull/1>
- Repository evidence ledger: `evidence/RUNTIME_RESULTS.md`.
- Safe-claim register: `docs/CLAIMS.md`.
