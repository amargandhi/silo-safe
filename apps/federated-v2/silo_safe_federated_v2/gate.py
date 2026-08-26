"""Fail-closed V2 gate: three reports, ClaimGuard, required NLI, baseline."""

from __future__ import annotations

from typing import Any, Iterable

from .baseline import baseline_receipt
from .claim_guard import NliDecisionError, NliFn, RelationEdge, resolve
from .contracts import (
    CASE_POLICY_VERSION,
    NLI_MODEL,
    NLI_REVISION,
    NLI_THRESHOLD,
    REFERENTS,
    REFERENT_SPECS,
    SCHEMA_VERSION,
    SILO_IDS,
    SiloReport,
    minimized_claim,
    validate_case_report,
    with_report_hash,
)


def _public_relation(edge: RelationEdge) -> dict[str, Any]:
    policy = REFERENT_SPECS[edge.referent]
    return {
        "referent": edge.referent,
        "left_silo": edge.left_silo,
        "right_silo": edge.right_silo,
        "relation": edge.relation,
        "basis": edge.basis,
        "critical": policy["critical"],
        "resolver": policy["resolver"],
        "left_claim": minimized_claim(edge.left),
        "right_claim": minimized_claim(edge.right),
        "nli_label": edge.nli_label,
        "nli_score": edge.nli_score,
    }


def _empty_baseline() -> dict[str, object]:
    return {
        "evaluated_referent_count": 0,
        "collapsed_referents": [],
        "discarded_distinct_value_count": 0,
        "retained_conflict_edge_count": 0,
    }


def evaluate_reports(
    reports: Iterable[SiloReport],
    *,
    scenario: str,
    nli: NliFn | None,
    federated_receipt: dict[str, Any],
) -> dict[str, Any]:
    provided = list(reports)
    reasons: list[str] = []
    by_silo: dict[str, SiloReport] = {}
    case_ids = {report.case_id for report in provided}
    if len(provided) != len(SILO_IDS):
        reasons.append("exactly three silo reports are required")
    for report in provided:
        if report.silo_id in by_silo:
            reasons.append("duplicate silo report received")
        by_silo[report.silo_id] = report
    if set(by_silo) != set(SILO_IDS):
        reasons.append("one or more required silos did not reply")
    if len(case_ids) != 1:
        reasons.append("silo reports did not identify the same case")
    for silo_id in SILO_IDS:
        report = by_silo.get(silo_id)
        if report is None:
            continue
        if report.status != "ok":
            reasons.append(f"{silo_id} report status was {report.status}")
        if report.source_record_count != len(REFERENTS):
            reasons.append(f"{silo_id} source record count was incomplete")
        if set(report.coverage) != set(REFERENTS):
            reasons.append(f"{silo_id} did not cover every required referent")
        if {claim.referent for claim in report.claims} != set(REFERENTS):
            reasons.append(f"{silo_id} did not provide every required claim")

    edges: list[RelationEdge] = []
    nli_status = "not-run-incomplete"
    if not reasons:
        if nli is None:
            reasons.append("required pinned NLI model was unavailable")
            nli_status = "unavailable"
        else:
            try:
                edges = resolve(provided, nli)
                nli_status = "ok"
            except (NliDecisionError, RuntimeError, ValueError, KeyError):
                reasons.append("required pinned NLI inference failed")
                edges = []
                nli_status = "unavailable"

    public_relations = [_public_relation(edge) for edge in edges] if not reasons else []
    agreements = [
        item for item in public_relations if item["relation"] == "CORROBORATES"
    ]
    issues = [
        item for item in public_relations if item["relation"] != "CORROBORATES"
    ]
    if reasons:
        verdict = "INCOMPLETE"
    elif issues:
        verdict = "HOLD"
    else:
        verdict = "READY_FOR_HUMAN_REVIEW"
    case_id = next(iter(case_ids)) if len(case_ids) == 1 else f"{scenario}-unknown"
    baseline = (
        baseline_receipt(provided, edges)
        if len(by_silo) == len(SILO_IDS)
        else _empty_baseline()
    )
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "scenario": scenario,
        "verdict": verdict,
        "reasons": reasons,
        "agreements": agreements,
        "issues": issues,
        "relations": public_relations,
        "silo_receipts": [
            {
                "silo_id": silo_id,
                "status": by_silo[silo_id].status,
                "claim_count": len(by_silo[silo_id].claims),
                "coverage": list(by_silo[silo_id].coverage),
                "extraction_mode": by_silo[silo_id].extraction_mode,
                "model_label": by_silo[silo_id].model_label,
            }
            for silo_id in SILO_IDS
            if silo_id in by_silo
        ],
        "privacy_receipt": {
            "raw_fields_forwarded": [],
            "withheld_evidence_count": sum(len(item.claims) for item in provided),
            "final_model_input": "sanitized V2 CaseReport only",
        },
        "policy_version": CASE_POLICY_VERSION,
        "limitations": [
            "synthetic fictional protocols",
            "decision support for human review only",
            "content hash proves reproducibility, not authenticity",
            "shared-host containers are not organizational isolation",
        ],
        "nli_receipt": {
            "model": NLI_MODEL,
            "revision": NLI_REVISION,
            "threshold": NLI_THRESHOLD,
            "evaluated_pair_count": sum(
                edge.nli_label is not None for edge in edges
            ),
            "status": nli_status,
        },
        "baseline_receipt": baseline,
        "federated_receipt": federated_receipt,
    }
    report = with_report_hash(report)
    validate_case_report(report)
    return report
