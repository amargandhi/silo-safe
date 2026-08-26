"""Deterministic, fail-closed comparison policy."""

from __future__ import annotations

from typing import Any, Iterable

from .contracts import (
    CASE_POLICY_VERSION,
    REFERENTS,
    REFERENT_SPECS,
    SCHEMA_VERSION,
    SILO_IDS,
    SiloReport,
    with_report_hash,
)

POLICY_VERSION = CASE_POLICY_VERSION
REQUIREMENTS: dict[str, dict[str, Any]] = REFERENT_SPECS


def _relation(referent: str, left: Any, right: Any, relation: str) -> dict[str, Any]:
    policy = REQUIREMENTS[referent]
    return {
        "referent": referent,
        "relation": relation,
        "critical": policy["critical"],
        "resolver": policy["resolver"],
        "hospital_a": {
            "claim_id": left.claim_id,
            "value": left.value,
            "value_type": left.value_type,
            "unit": left.unit,
            "evidence_token": left.evidence_token,
        },
        "hospital_b": {
            "claim_id": right.claim_id,
            "value": right.value,
            "value_type": right.value_type,
            "unit": right.unit,
            "evidence_token": right.evidence_token,
        },
    }


def evaluate_reports(reports: Iterable[SiloReport], *, scenario: str) -> dict[str, Any]:
    """Produce a sanitized CaseReport. Language models cannot override it."""
    provided = list(reports)
    reasons: list[str] = []
    by_silo: dict[str, SiloReport] = {}
    case_ids = {report.case_id for report in provided}
    if len(provided) != len(SILO_IDS):
        reasons.append("exactly two silo reports are required")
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

    relations: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    agreements: list[dict[str, Any]] = []
    if not reasons:
        left = {claim.referent: claim for claim in by_silo["hospital-a"].claims}
        right = {claim.referent: claim for claim in by_silo["hospital-b"].claims}
        for referent in REFERENTS:
            a_claim = left[referent]
            b_claim = right[referent]
            if a_claim.value_type != b_claim.value_type or a_claim.unit != b_claim.unit:
                item = _relation(referent, a_claim, b_claim, "UNDECIDED")
                issues.append(item)
            elif a_claim.value == b_claim.value:
                item = _relation(referent, a_claim, b_claim, "AGREES")
                agreements.append(item)
            else:
                item = _relation(referent, a_claim, b_claim, "CONFLICTS")
                issues.append(item)
            relations.append(item)

    if reasons:
        verdict = "INCOMPLETE"
    elif issues:
        verdict = "HOLD"
    else:
        verdict = "READY_FOR_HUMAN_REVIEW"

    case_id = next(iter(case_ids)) if len(case_ids) == 1 else f"{scenario}-unknown"
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "scenario": scenario,
        "verdict": verdict,
        "reasons": reasons,
        "agreements": agreements,
        "issues": issues,
        "relations": relations,
        "silo_receipts": [
            {
                "silo_id": silo_id,
                "status": by_silo[silo_id].status,
                "claim_count": len(by_silo[silo_id].claims),
                "coverage": list(by_silo[silo_id].coverage),
                "extraction_mode": by_silo[silo_id].extraction_mode,
            }
            for silo_id in SILO_IDS
            if silo_id in by_silo
        ],
        "privacy_receipt": {
            "raw_fields_forwarded": [],
            "withheld_evidence_count": sum(len(item.claims) for item in provided),
            "final_model_input": "sanitized CaseReport only",
        },
        "policy_version": POLICY_VERSION,
        "limitations": [
            "synthetic fictional protocols",
            "decision support for human review only",
            "execution isolation depends on the selected deployment configuration",
        ],
    }
    return with_report_hash(report)
