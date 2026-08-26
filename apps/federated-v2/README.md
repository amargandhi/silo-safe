# SiloSafe ClaimGuard V2

This Flower Framework app is the V2 judged data path. Three ClientApps extract
strict typed claims from three separately mounted fictional hospital datasets.
The ServerApp compares every cross-silo pair with a new adaptation of the
teammate ClaimGuard design: structural types first, then a required pinned
DeBERTa NLI model for the single free-text referent.

The model is `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` at immutable
revision `6f5cf0a2b59cabb106aca4c287eed12e357e90eb`, with a `0.70` policy
threshold. The container image bakes the checkpoint during build and runtime
loading is offline-only. Missing weights, invalid labels, inference failure,
or missing node evidence produces `INCOMPLETE`; low-confidence NLI produces an
`UNDECIDED` edge and `HOLD`.

The majority baseline sees the identical minimized claim ledger. In the
conflict case, Hospitals A and C agree while Hospital B dissents. Majority vote
would collapse four referents; ClaimGuard retains all pairwise disagreements.

Raw quotes are used only inside each ClientApp for grounding checks. They are
not present in SiloReports, pairwise relations, NLI receipts, the final
CaseReport, or the AgentApp handoff.

ClaimGuard attribution and the reused NLI design are documented in the root
`ATTRIBUTION.md`. This V2 implementation preserves SiloSafe's existing wire
`Claim` type and adapts it internally rather than copying the prototype type.
