import json

import pytest

from silo_safe_agent.contracts import Claim, ContractError
from silo_safe_agent.extract import deterministic_report, unavailable_report
from silo_safe_agent.fixtures import load_fixture
from silo_safe_agent.gate import evaluate_reports


def _reports(scenario: str):
    return [
        deterministic_report(load_fixture(scenario, "hospital-a")),
        deterministic_report(load_fixture(scenario, "hospital-b")),
    ]


def test_conflict_case_has_expected_hold() -> None:
    result = evaluate_reports(_reports("conflict"), scenario="conflict")
    assert result["verdict"] == "HOLD"
    assert len(result["agreements"]) == 3
    assert len(result["issues"]) == 3
    assert all(item["critical"] for item in result["issues"])


def test_harmonized_case_is_ready_for_human_review() -> None:
    result = evaluate_reports(_reports("harmonized"), scenario="harmonized")
    assert result["verdict"] == "READY_FOR_HUMAN_REVIEW"
    assert len(result["agreements"]) == 6
    assert result["issues"] == []


def test_timeout_is_incomplete() -> None:
    report_a = deterministic_report(load_fixture("timeout", "hospital-a"))
    report_b = unavailable_report(report_a.case_id, "hospital-b", "timeout")
    result = evaluate_reports([report_a, report_b], scenario="timeout")
    assert result["verdict"] == "INCOMPLETE"
    assert any("hospital-b" in item for item in result["reasons"])


def test_referent_type_mismatch_is_rejected_by_contract() -> None:
    original = _reports("harmonized")[1].claims[0]
    with pytest.raises(ContractError):
        Claim(
            claim_id=original.claim_id,
            referent="monitoring_interval",
            value="raw text",
            value_type="text",
            unit="text",
            evidence_token=original.evidence_token,
            confidence=original.confidence,
        )


def test_report_hash_is_deterministic_and_contains_no_raw_quotes() -> None:
    first = evaluate_reports(_reports("conflict"), scenario="conflict")
    second = evaluate_reports(_reports("conflict"), scenario="conflict")
    assert first["report_hash"] == second["report_hash"]
    wire = json.dumps(first)
    for silo_id in ("hospital-a", "hospital-b"):
        fixture = load_fixture("conflict", silo_id)
        assert fixture["canary"] not in wire
        assert all(record["quote"] not in wire for record in fixture["records"])
