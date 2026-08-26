# Attribution

SiloSafe was prepared by Amar Gandhi and collaborators for the 2026
Collaborative Agent Hackathon.

The deterministic relation and disclosure design was informed by an earlier
teammate prototype called ClaimGuard. That prototype is not copied wholesale:
SiloSafe uses a new typed contract, strict validation, fail-closed verdict
policy, synthetic fixtures, Flower AgentApp integration, and a separate Flower
Framework proof. Credit is included with the teammate's permission.

SiloSafe V2 adapts the prototype's deterministic-first comparison seam and its
NLI label-mapping approach. The original `claimguard.py`, `aggregate.py`, and
`nli.py` were supplied by the teammate on the shared hackathon drive. V2 keeps
SiloSafe's existing public `Claim` type, adds an explicit adapter, compares all
three cross-silo pairs, uses stricter fail-closed verdict rules, and emits new
privacy, NLI, baseline, and federated receipts. No raw prototype corpus is
packaged in either Flower app.

The required NLI checkpoint is
`MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`, MIT licensed on Hugging Face,
at revision `6f5cf0a2b59cabb106aca4c287eed12e357e90eb`. Its model card credits
Moritz Laurer, Wouter van Atteveldt, Andreu Salleras Casas, and Kasper Welbers.

Flower is a trademark of Flower Labs GmbH. This project is an independent
hackathon entry and is not endorsed for clinical use.
