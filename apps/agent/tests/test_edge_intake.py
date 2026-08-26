import json

import pytest
from flwr.app import Context, RecordDict

from silo_safe_agent.agent_app import (
    EDGE_LINK_STATE_KEY,
    EDGE_STATE_KEY,
    STATE_KEY,
    main,
)
from silo_safe_agent.edge_intake import (
    EDGE_STATUS_INCOMPLETE,
    EDGE_STATUS_PROPOSED,
    evaluate_edge_receipt,
    link_edge_to_case,
    unavailable_edge_receipt,
)
from silo_safe_agent.extract import deterministic_report
from silo_safe_agent.fixtures import load_fixture
from silo_safe_agent.gate import evaluate_reports


CARD_TEXT = (
    "SYNTHETIC AMENDMENT\n"
    "HOSPITAL B\n"
    "MONITORING INTERVAL: 4 HOURS\n"
    "REVIEW REQUIRED"
)


def _event(**overrides):
    event = {
        "event_id": "edge-demo-001",
        "device_id": "jetson-ocr-1",
        "captured_at": "2026-08-26T10:30:00+00:00",
        "device_captured_at": "2026-08-26T10:30:00+00:00",
        "clock_status": "ok",
        "text": CARD_TEXT,
        "mean_confidence": 96.4,
        "low_confidence_words": [],
        "image_transmitted": False,
    }
    event.update(overrides)
    return event


class RecordingResponses:
    def __init__(self):
        self.calls = []

    def create(self, request):
        self.calls.append(request)
        return {"output": []}


class RecordingAgent:
    def __init__(self):
        self.responses = RecordingResponses()


def _context(event, *, user_input="/run conflict --edge-silo"):
    return Context(
        run_id=7,
        node_id=0,
        node_config={},
        state=RecordDict(),
        run_config={
            "agent.input": user_input,
            "agent.model": "test/model",
            "agent.extraction-mode": "deterministic",
            "agent.edge-receipt": json.dumps(event),
        },
    )


def test_valid_card_becomes_sanitized_untrusted_proposal() -> None:
    receipt = evaluate_edge_receipt(json.dumps(_event()))
    assert receipt["status"] == EDGE_STATUS_PROPOSED
    assert receipt["proposal"] == {
        "silo_id": "hospital-b",
        "referent": "monitoring_interval",
        "value": 240,
        "value_type": "duration",
        "unit": "minutes",
        "authority": "untrusted proposal only",
    }
    assert CARD_TEXT not in json.dumps(receipt)
    assert receipt["image_transmitted"] is False


def test_missing_optional_edge_silo_fails_closed() -> None:
    receipt = unavailable_edge_receipt("optional edge silo returned no receipt")
    assert receipt["status"] == EDGE_STATUS_INCOMPLETE
    assert receipt["proposal"] is None
    assert receipt["reasons"] == ["optional edge silo returned no receipt"]


def test_low_confidence_card_fails_closed_without_persisting_text() -> None:
    receipt = evaluate_edge_receipt(
        json.dumps(_event(mean_confidence=71.0, low_confidence_words=["HOURS"]))
    )
    assert receipt["status"] == EDGE_STATUS_INCOMPLETE
    assert receipt["proposal"] is None
    assert len(receipt["reasons"]) == 2
    assert CARD_TEXT not in json.dumps(receipt)


def test_uncontrolled_text_cannot_become_a_proposal() -> None:
    receipt = evaluate_edge_receipt(
        json.dumps(_event(text="Hospital B says this is probably fine"))
    )
    assert receipt["status"] == EDGE_STATUS_INCOMPLETE
    assert receipt["proposal"] is None


def test_image_upload_claim_fails_closed() -> None:
    receipt = evaluate_edge_receipt(json.dumps(_event(image_transmitted=True)))
    assert receipt["status"] == EDGE_STATUS_INCOMPLETE
    assert any("image stayed local" in reason for reason in receipt["reasons"])


def test_proposal_is_linked_but_never_applied_to_case() -> None:
    reports = [
        deterministic_report(load_fixture("conflict", silo_id))
        for silo_id in ("hospital-a", "hospital-b")
    ]
    case_report = evaluate_reports(reports, scenario="conflict")
    link = link_edge_to_case(
        evaluate_edge_receipt(json.dumps(_event())), case_report
    )
    assert link["proposal_status"] == "NOT_APPLIED"
    assert link["target_current_value"] == 360
    assert link["proposed_value"] == 240
    assert link["would_match_other_silo"] is True
    assert link["case_verdict"] == "HOLD"
    assert link["case_verdict_unchanged"] is True


def test_valid_edge_addon_preserves_normal_case_report(capsys) -> None:
    agent = RecordingAgent()
    context = _context(_event())
    main(agent, context)

    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    receipt = json.loads(context.state.config_records[EDGE_STATE_KEY]["json"])
    link = json.loads(context.state.config_records[EDGE_LINK_STATE_KEY]["json"])
    assert report["verdict"] == "HOLD"
    assert receipt["status"] == EDGE_STATUS_PROPOSED
    assert link["proposal_status"] == "NOT_APPLIED"
    assert len(agent.responses.calls) == 1
    assert "edge_intake" not in json.loads(agent.responses.calls[0]["input"])
    output = capsys.readouterr().out
    assert "SILOSAFE_EDGE_RECEIPT=" in output
    assert "SILOSAFE_EDGE_CASE_LINK=" in output
    assert CARD_TEXT not in output


def test_incomplete_edge_addon_stops_before_council() -> None:
    agent = RecordingAgent()
    context = _context(_event(mean_confidence=70.0))
    main(agent, context)

    assert STATE_KEY not in context.state.config_records
    receipt = json.loads(context.state.config_records[EDGE_STATE_KEY]["json"])
    assert receipt["status"] == EDGE_STATUS_INCOMPLETE
    assert EDGE_LINK_STATE_KEY not in context.state.config_records
    assert len(agent.responses.calls) == 1
    request_payload = json.loads(agent.responses.calls[0]["input"])
    assert request_payload["edge_receipt"]["status"] == EDGE_STATUS_INCOMPLETE
    assert CARD_TEXT not in agent.responses.calls[0]["input"]


def test_receipt_cannot_activate_jetson_without_explicit_flag() -> None:
    agent = RecordingAgent()
    context = _context(_event(), user_input="/run conflict")
    with pytest.raises(ValueError, match="explicit --edge-silo"):
        main(agent, context)


def test_requested_but_missing_jetson_receipt_fails_closed() -> None:
    agent = RecordingAgent()
    context = _context(_event())
    context.run_config["agent.edge-receipt"] = ""
    main(agent, context)

    assert STATE_KEY not in context.state.config_records
    receipt = json.loads(context.state.config_records[EDGE_STATE_KEY]["json"])
    assert receipt["status"] == EDGE_STATUS_INCOMPLETE
    assert receipt["proposal"] is None
    assert receipt["reasons"] == ["optional Jetson intake returned no receipt"]
