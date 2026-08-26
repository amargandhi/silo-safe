import base64
import copy
import json
import sys
from pathlib import Path

import pytest
from flwr.app import Context, RecordDict

from silo_safe_agent.agent_app import (
    EDGE_LINK_STATE_KEY,
    EDGE_STATE_KEY,
    STATE_KEY,
    V2_STATE_KEY,
    ingest_payload_from_input,
    main,
)

FEDERATED_ROOT = Path(__file__).resolve().parents[2] / "federated-v2"
sys.path.insert(0, str(FEDERATED_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from prepare_v2_ingest import prepare_ingest_command  # noqa: E402
from silo_safe_federated_v2.extract import deterministic_report  # noqa: E402
from silo_safe_federated_v2.fixtures import load_fixture  # noqa: E402
from silo_safe_federated_v2.gate import evaluate_reports  # noqa: E402


def semantic_nli(premise: str, hypothesis: str):
    left_negated = "not required" in premise.lower()
    right_negated = "not required" in hypothesis.lower()
    return ("contradiction", 0.99) if left_negated != right_negated else ("entailment", 0.96)


def report() -> dict:
    reports = [
        deterministic_report(load_fixture("conflict", silo_id))
        for silo_id in ("hospital-a", "hospital-b", "hospital-c")
    ]
    receipt = {
        "requested_node_ids": [101, 202, 303],
        "reply_node_ids": [101, 202, 303],
        "distinct_reply_count": 3,
        "runtime_claim": "three virtual SuperNodes; not a physical isolation claim",
        "worker_runtime": [
            {
                "node_id": node_id,
                "silo_id": silo_id,
                "extraction_mode": "deterministic",
                "model_label": "deterministic-replay",
            }
            for node_id, silo_id in zip(
                (101, 202, 303),
                ("hospital-a", "hospital-b", "hospital-c"),
                strict=True,
            )
        ],
    }
    return evaluate_reports(
        reports,
        scenario="conflict",
        nli=semantic_nli,
        federated_receipt=receipt,
    )


def command(candidate: dict) -> str:
    encoded = base64.urlsafe_b64encode(
        json.dumps(candidate, sort_keys=True, separators=(",", ":")).encode()
    ).decode().rstrip("=")
    return f"/ingest {encoded}"


class FakeResponses:
    def __init__(self) -> None:
        self.calls = []

    def create(self, request):
        self.calls.append(request)
        return {"output": []}


class FakeAgent:
    def __init__(self) -> None:
        self.responses = FakeResponses()


def context(
    user_input: str,
    state: RecordDict | None = None,
    edge_receipt: str | None = None,
) -> Context:
    run_config = {"agent.input": user_input, "agent.model": "test/model"}
    if edge_receipt is not None:
        run_config["agent.edge-receipt"] = edge_receipt
    return Context(
        run_id=1,
        node_id=0,
        node_config={},
        state=state or RecordDict(),
        run_config=run_config,
    )


def edge_event(**overrides) -> dict:
    event = {
        "event_id": "edge-demo-v2-001",
        "device_id": "jetson-ocr-1",
        "captured_at": "2026-08-26T10:30:00+00:00",
        "device_captured_at": "2026-08-26T10:30:00+00:00",
        "clock_status": "ok",
        "text": (
            "SYNTHETIC AMENDMENT\n"
            "HOSPITAL B\n"
            "MONITORING INTERVAL: 4 HOURS\n"
            "REVIEW REQUIRED"
        ),
        "mean_confidence": 96.4,
        "low_confidence_words": [],
        "image_transmitted": False,
    }
    event.update(overrides)
    return event


def test_ingest_then_follow_up_reuses_validated_state() -> None:
    candidate = report()
    agent = FakeAgent()
    ctx = context(command(candidate))
    main(agent, ctx)
    assert V2_STATE_KEY in ctx.state.config_records
    assert STATE_KEY not in ctx.state.config_records
    first = json.loads(agent.responses.calls[-1]["input"])
    assert first["case_report"]["report_hash"] == candidate["report_hash"]
    ctx.run_config["agent.input"] = "Which hospital dissents?"
    main(agent, ctx)
    assert len(agent.responses.calls) == 2
    follow_up = json.loads(agent.responses.calls[-1]["input"])
    assert follow_up["mode"] == "follow-up"
    assert follow_up["case_report"]["report_hash"] == candidate["report_hash"]


def test_bad_hash_is_rejected() -> None:
    candidate = copy.deepcopy(report())
    candidate["verdict"] = "READY_FOR_HUMAN_REVIEW"
    with pytest.raises(ValueError, match="strict V2 validation"):
        ingest_payload_from_input(command(candidate))


def test_extra_field_is_rejected() -> None:
    candidate = report() | {"raw_document": "secret"}
    with pytest.raises(ValueError, match="strict V2 validation"):
        ingest_payload_from_input(command(candidate))


def test_malformed_encoding_is_rejected() -> None:
    with pytest.raises(ValueError, match="malformed base64url"):
        ingest_payload_from_input("/ingest !!!")


def test_oversized_payload_is_rejected() -> None:
    encoded = base64.urlsafe_b64encode(b"x" * 100_001).decode().rstrip("=")
    with pytest.raises(ValueError, match="exceeds 100 KB"):
        ingest_payload_from_input(f"/ingest {encoded}")


def test_final_model_input_contains_no_fixture_quotes() -> None:
    candidate = report()
    agent = FakeAgent()
    ctx = context(command(candidate))
    main(agent, ctx)
    final_input = agent.responses.calls[-1]["input"]
    for silo_id in ("hospital-a", "hospital-b", "hospital-c"):
        fixture = load_fixture("conflict", silo_id)
        assert fixture["canary"] not in final_input
        assert all(record["quote"] not in final_input for record in fixture["records"])


def test_saved_log_prepares_an_exact_round_trip_command() -> None:
    candidate = report()
    log = "INFO start\n\x1b[92mSILOSAFE_CASE_REPORT=" + json.dumps(candidate) + "\x1b[0m\n"
    prepared = prepare_ingest_command(log)
    assert ingest_payload_from_input(prepared) == candidate


def test_v2_ingest_links_sanitized_jetson_proposal_without_applying_it() -> None:
    candidate = report()
    raw_event = json.dumps(edge_event())
    agent = FakeAgent()
    ctx = context(command(candidate) + " --edge-silo", edge_receipt=raw_event)
    main(agent, ctx)

    link = json.loads(ctx.state.config_records[EDGE_LINK_STATE_KEY]["json"])
    assert V2_STATE_KEY in ctx.state.config_records
    assert EDGE_STATE_KEY in ctx.state.config_records
    assert link["proposal_status"] == "NOT_APPLIED"
    assert link["source_case_report_hash"] == candidate["report_hash"]
    assert link["target_silo"] == "hospital-b"
    assert link["target_current_value"] == 360
    assert link["proposed_value"] == 240
    assert link["would_match_silos"] == ["hospital-a", "hospital-c"]
    assert link["case_verdict"] == "HOLD"
    assert link["case_verdict_unchanged"] is True

    final_input = agent.responses.calls[-1]["input"]
    final_payload = json.loads(final_input)
    assert final_payload["edge_proposal_link"] == link
    assert edge_event()["text"] not in final_input

    ctx.run_config["agent.input"] = "What did the Jetson propose?"
    main(agent, ctx)
    follow_up = json.loads(agent.responses.calls[-1]["input"])
    assert follow_up["edge_proposal_link"] == link


def test_incomplete_jetson_receipt_blocks_v2_ingest() -> None:
    candidate = report()
    agent = FakeAgent()
    ctx = context(
        command(candidate) + " --edge-silo",
        edge_receipt=json.dumps(edge_event(mean_confidence=70.0)),
    )
    main(agent, ctx)

    assert V2_STATE_KEY not in ctx.state.config_records
    assert EDGE_STATE_KEY in ctx.state.config_records
    assert EDGE_LINK_STATE_KEY not in ctx.state.config_records
    request = json.loads(agent.responses.calls[-1]["input"])
    assert request["edge_receipt"]["status"] == "INCOMPLETE"


def test_v2_receipt_cannot_activate_jetson_without_explicit_flag() -> None:
    candidate = report()
    agent = FakeAgent()
    ctx = context(command(candidate), edge_receipt=json.dumps(edge_event()))
    with pytest.raises(ValueError, match="explicit --edge-silo"):
        main(agent, ctx)
