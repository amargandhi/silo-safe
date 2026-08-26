import copy
import json

import pytest

from silo_safe_agent.contracts import (
    Claim,
    ContractError,
    SiloReport,
    validate_case_report,
    with_report_hash,
)
from silo_safe_agent.extract import deterministic_report, validate_worker_output
from silo_safe_agent.fixtures import load_fixture
from silo_safe_agent.gate import evaluate_reports


def test_string_false_is_not_a_boolean() -> None:
    fixture = load_fixture("conflict", "hospital-b")
    raw = json.dumps(
        {
            "claims": [
                {
                    "referent": item["referent"],
                    "quote": item["quote"],
                    "value": "false"
                    if item["referent"] == "anticoagulant_policy"
                    else item["value"],
                    "value_type": item["value_type"],
                    "unit": item["unit"],
                    "confidence": 1.0,
                }
                for item in fixture["records"]
            ]
        }
    )
    report = validate_worker_output(fixture, raw)
    assert report.status == "error"
    assert "anticoagulant_policy" not in report.coverage


def test_public_claim_rejects_quote_field() -> None:
    claim = deterministic_report(load_fixture("conflict", "hospital-a")).claims[0]
    candidate = claim.as_dict() | {"quote": "raw source"}
    with pytest.raises(ContractError):
        Claim.from_dict(candidate)


def test_silo_report_round_trip_is_minimized() -> None:
    fixture = load_fixture("conflict", "hospital-a")
    report = deterministic_report(fixture)
    restored = SiloReport.from_json(report.to_json())
    assert restored == report
    assert fixture["canary"] not in report.to_json()
    assert all(item["quote"] not in report.to_json() for item in fixture["records"])


def test_model_output_missing_claim_fails_closed() -> None:
    fixture = load_fixture("conflict", "hospital-a")
    report = validate_worker_output(fixture, '{"claims": []}')
    assert report.status == "error"
    assert report.coverage == ()


def test_oversized_wire_report_is_rejected() -> None:
    with pytest.raises(ContractError):
        SiloReport.from_json(" " * 40_001)


def test_low_confidence_claim_is_rejected() -> None:
    claim = deterministic_report(load_fixture("conflict", "hospital-a")).claims[0]
    with pytest.raises(ContractError):
        Claim(
            claim_id=claim.claim_id,
            referent=claim.referent,
            value=claim.value,
            value_type=claim.value_type,
            unit=claim.unit,
            evidence_token=claim.evidence_token,
            confidence=0.1,
        )


def test_ok_report_cannot_carry_errors() -> None:
    report = deterministic_report(load_fixture("conflict", "hospital-a"))
    candidate = report.as_dict()
    candidate["errors"] = ["hidden warning"]
    with pytest.raises(ContractError):
        SiloReport.from_dict(candidate)


def test_empty_ready_report_is_rejected_even_with_recomputed_hash() -> None:
    reports = [
        deterministic_report(load_fixture("harmonized", silo_id))
        for silo_id in ("hospital-a", "hospital-b")
    ]
    candidate = evaluate_reports(reports, scenario="harmonized")
    candidate["relations"] = []
    candidate["agreements"] = []
    candidate["issues"] = []
    candidate["silo_receipts"] = []
    candidate = with_report_hash(candidate)
    with pytest.raises(ContractError, match="complete silo reports"):
        validate_case_report(candidate)


def test_forged_agreement_is_rejected_even_with_recomputed_hash() -> None:
    reports = [
        deterministic_report(load_fixture("conflict", silo_id))
        for silo_id in ("hospital-a", "hospital-b")
    ]
    candidate = evaluate_reports(reports, scenario="conflict")
    candidate = copy.deepcopy(candidate)
    for relation in candidate["relations"]:
        relation["relation"] = "AGREES"
    candidate["agreements"] = copy.deepcopy(candidate["relations"])
    candidate["issues"] = []
    candidate["verdict"] = "READY_FOR_HUMAN_REVIEW"
    candidate = with_report_hash(candidate)
    with pytest.raises(ContractError, match="typed values"):
        validate_case_report(candidate)
