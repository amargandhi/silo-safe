import json

import pytest
from flwr.app import ConfigRecord, Context, RecordDict

from silo_safe_agent.agent_app import (
    STATE_KEY,
    _private_response,
    main,
    run_request_from_input,
    scenario_from_input,
)
from silo_safe_agent.fixtures import load_fixture


class FakeResponses:
    def __init__(self, *, malformed_silo: str | None = None) -> None:
        self.calls: list[dict] = []
        self.malformed_silo = malformed_silo

    def create(self, request: dict) -> dict:
        self.calls.append(request)
        if "dataset-scoped protocol extraction worker" not in request["instructions"]:
            verdict = json.loads(request["input"])["case_report"]["verdict"]
            return {
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": verdict}],
                    }
                ]
            }
        payload = json.loads(request["input"])
        silo_id = payload["silo_id"]
        if silo_id == self.malformed_silo:
            return {"output": [{"type": "message", "content": "not-json"}]}
        scenario = payload["case_id"].split("-")[1]
        fixture = load_fixture(scenario, silo_id)
        claims = [
            {
                "referent": item["referent"],
                "quote": item["quote"],
                "value": item["value"],
                "value_type": item["value_type"],
                "unit": item["unit"],
                "confidence": 0.99,
            }
            for item in fixture["records"]
        ]
        return {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {"type": "output_text", "text": json.dumps({"claims": claims})}
                    ],
                }
            ]
        }


class FakeAgent:
    def __init__(self, *, malformed_silo: str | None = None) -> None:
        self.responses = FakeResponses(malformed_silo=malformed_silo)


def _context(user_input: str, state: RecordDict | None = None) -> Context:
    return Context(
        run_id=1,
        node_id=0,
        node_config={},
        state=state or RecordDict(),
        run_config={
            "agent.input": user_input,
            "agent.model": "test/model",
            "agent.extraction-mode": "model",
        },
    )


def test_scenario_parser_requires_explicit_run() -> None:
    assert scenario_from_input("/run conflict") == "conflict"
    assert run_request_from_input("/run conflict --edge-silo") == (
        "conflict",
        True,
    )
    assert scenario_from_input("What conflicts?") is None
    with pytest.raises(ValueError):
        scenario_from_input("/run unknown")
    with pytest.raises(ValueError):
        scenario_from_input("/run conflict --unknown")


def test_first_turn_two_workers_then_follow_up_uses_saved_report() -> None:
    state = RecordDict(
        {"items": ConfigRecord({"json": [json.dumps({"role": "user", "content": "/run conflict"})]})}
    )
    agent = FakeAgent()
    context = _context("/run conflict", state)
    main(agent, context)
    assert len(agent.responses.calls) == 3
    worker_calls = agent.responses.calls[:2]
    assert json.loads(worker_calls[0]["input"])["silo_id"] == "hospital-a"
    assert json.loads(worker_calls[1]["input"])["silo_id"] == "hospital-b"
    final_payload = json.loads(agent.responses.calls[2]["input"])
    assert final_payload["case_report"]["verdict"] == "HOLD"
    assert context.state.config_records[STATE_KEY]["json"]

    context.run_config["agent.input"] = "Which rules disagree?"
    main(agent, context)
    assert len(agent.responses.calls) == 4
    follow_up = json.loads(agent.responses.calls[-1]["input"])
    assert follow_up["mode"] == "follow-up"
    assert follow_up["case_report"]["report_hash"] == final_payload["case_report"]["report_hash"]


def test_final_input_and_persisted_report_contain_no_fixture_text() -> None:
    agent = FakeAgent()
    context = _context("/run conflict")
    main(agent, context)
    final_input = agent.responses.calls[-1]["input"]
    state_json = context.state.config_records[STATE_KEY]["json"]
    for silo_id in ("hospital-a", "hospital-b"):
        fixture = load_fixture("conflict", silo_id)
        assert fixture["canary"] not in final_input
        assert fixture["canary"] not in state_json
        for record in fixture["records"]:
            assert record["quote"] not in final_input
            assert record["quote"] not in state_json


def test_privacy_probe_reaches_worker_but_not_final_model() -> None:
    agent = FakeAgent()
    context = _context("/run conflict")
    main(agent, context)
    final_input = agent.responses.calls[-1]["input"]
    for call, silo_id in zip(agent.responses.calls[:2], ("hospital-a", "hospital-b")):
        canary = load_fixture("conflict", silo_id)["canary"]
        assert canary in call["input"]
        assert canary not in final_input


def test_private_response_restores_original_history() -> None:
    context = _context("/run conflict")
    context.state.config_records["items"] = ConfigRecord(
        {"json": [json.dumps({"role": "user", "content": "/run conflict"})]}
    )
    original = list(context.state.config_records["items"]["json"])

    class MutatingResponses:
        def create(self, request):
            context.state.config_records["items"]["json"] = original + [
                request["input"],
                "RAW_WORKER_DRAFT",
            ]
            return {"output": []}

    class MutatingAgent:
        responses = MutatingResponses()

    _private_response(MutatingAgent(), context, {"input": "RAW_REQUEST"})
    assert context.state.config_records["items"]["json"] == original


def test_corrupt_saved_case_is_not_forwarded() -> None:
    state = RecordDict(
        {
            STATE_KEY: ConfigRecord(
                {
                    "json": json.dumps(
                        {
                            "verdict": "READY_FOR_HUMAN_REVIEW",
                            "raw_protocol": "secret",
                        }
                    )
                }
            )
        }
    )
    agent = FakeAgent()
    context = _context("What is the result?", state)
    with pytest.raises(ValueError, match="start with /run"):
        main(agent, context)
    assert agent.responses.calls == []


def test_worker_a_never_receives_worker_b_records_and_vice_versa() -> None:
    agent = FakeAgent()
    context = _context("/run conflict")
    main(agent, context)
    a_input = agent.responses.calls[0]["input"]
    b_input = agent.responses.calls[1]["input"]
    a_fixture = load_fixture("conflict", "hospital-a")
    b_fixture = load_fixture("conflict", "hospital-b")
    assert b_fixture["records"][0]["quote"] not in a_input
    assert a_fixture["records"][0]["quote"] not in b_input


def test_malformed_worker_cannot_become_ready() -> None:
    agent = FakeAgent(malformed_silo="hospital-b")
    context = _context("/run harmonized")
    main(agent, context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "INCOMPLETE"


def test_timeout_calls_one_worker_and_is_incomplete() -> None:
    agent = FakeAgent()
    context = _context("/run timeout")
    main(agent, context)
    assert len(agent.responses.calls) == 2
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "INCOMPLETE"
