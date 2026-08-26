import json
from pathlib import Path

import httpx
import pytest
from flwr.app import ConfigRecord, Context, Message, RecordDict

from silo_safe_federated import client_app
from silo_safe_federated.client_app import extract
from silo_safe_federated.fixtures import load_fixture
from silo_safe_federated.model_provider import (
    ModelProviderError,
    model_settings,
    request_model_output,
)
from silo_safe_federated.server_app import STATE_KEY, main


class FakeGrid:
    def __init__(self, *, drop_node: int | None = None) -> None:
        self.node_ids = [101, 202]
        self.drop_node = drop_node

    def get_node_ids(self):
        return list(self.node_ids)

    def create_message(self, content, message_type, dst_node_id, group_id, ttl=None):
        return Message(
            content=content,
            dst_node_id=dst_node_id,
            message_type=message_type,
            group_id=group_id,
            ttl=ttl,
        )

    def send_and_receive(self, messages, timeout=None):
        replies = []
        for message in messages:
            if message.metadata.dst_node_id == self.drop_node:
                continue
            partition = 0 if message.metadata.dst_node_id == 101 else 1
            context = Context(
                run_id=1,
                node_id=message.metadata.dst_node_id,
                node_config={
                    "partition-id": partition,
                    "num-partitions": 2,
                    "silo-id": "hospital-a" if partition == 0 else "hospital-b",
                },
                state=RecordDict(),
                run_config={},
            )
            replies.append(extract(message, context))
        return replies


def _context(scenario: str) -> Context:
    return Context(
        run_id=1,
        node_id=0,
        node_config={},
        state=RecordDict(),
        run_config={
            "scenario": scenario,
            "extraction-mode": "deterministic",
            "runtime-profile": "simulation",
        },
    )


def test_two_distinct_nodes_produce_hold() -> None:
    context = _context("conflict")
    main(FakeGrid(), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "HOLD"
    assert report["federated_receipt"]["distinct_reply_count"] == 2
    assert report["federated_receipt"]["reply_node_ids"] == [101, 202]
    assert {
        row["extraction_mode"]
        for row in report["federated_receipt"]["worker_runtime"]
    } == {"deterministic"}


def test_missing_node_is_incomplete() -> None:
    context = _context("harmonized")
    main(FakeGrid(drop_node=202), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "INCOMPLETE"
    assert report["federated_receipt"]["distinct_reply_count"] == 1


def test_timeout_case_is_incomplete() -> None:
    context = _context("timeout")
    main(FakeGrid(), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "INCOMPLETE"


def test_client_rejects_malformed_request() -> None:
    message = Message(
        content=RecordDict(
            {"request": ConfigRecord({"scenario": "unknown", "schema": "0"})}
        ),
        dst_node_id=101,
        message_type="query.extract",
    )
    context = Context(
        run_id=1,
        node_id=101,
        node_config={
            "partition-id": 0,
            "num-partitions": 2,
            "silo-id": "hospital-a",
        },
        state=RecordDict(),
        run_config={},
    )
    reply = extract(message, context)
    payload = json.loads(reply.content.config_records["report"]["json"])
    assert payload["status"] == "error"
    assert payload["claims"] == []


def test_client_rejects_partition_and_silo_identity_mismatch() -> None:
    message = Message(
        content=RecordDict(
            {
                "request": ConfigRecord(
                    {
                        "scenario": "conflict",
                        "schema": "1.0",
                        "extraction-mode": "deterministic",
                    }
                )
            }
        ),
        dst_node_id=101,
        message_type="query.extract",
    )
    context = Context(
        run_id=1,
        node_id=101,
        node_config={
            "partition-id": 0,
            "num-partitions": 2,
            "silo-id": "hospital-b",
        },
        state=RecordDict(),
        run_config={},
    )
    payload = json.loads(extract(message, context).content.config_records["report"]["json"])
    assert payload["status"] == "error"
    assert payload["claims"] == []


def _candidate(fixture: dict) -> str:
    return json.dumps(
        {
            "claims": [
                {
                    "referent": item["referent"],
                    "quote": item["quote"],
                    "value": item["value"],
                    "value_type": item["value_type"],
                    "unit": item["unit"],
                    "confidence": 0.98,
                }
                for item in fixture["records"]
            ]
        }
    )


def test_model_provider_calls_full_responses_endpoint_without_leaking_key() -> None:
    fixture = load_fixture("conflict", "hospital-a")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://models.invalid/v1/responses"
        assert request.headers["authorization"] == "Bearer test-secret"
        body = json.loads(request.content)
        assert body["model"] == "test/model-a"
        return httpx.Response(
            200,
            json={
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": _candidate(fixture)}],
                    }
                ]
            },
        )

    text, label = request_model_output(
        fixture,
        environment={
            "FLWR_MODEL_API_ENDPOINT": "https://models.invalid/v1/responses",
            "FLWR_MODEL_API_KEY": "test-secret",
            "SILOSAFE_MODEL": "test/model-a",
            "SILOSAFE_MODEL_LABEL": "AMD test worker A",
        },
        transport=httpx.MockTransport(handler),
    )
    assert json.loads(text)["claims"]
    assert label == "AMD test worker A"


def test_model_provider_requires_explicit_endpoint() -> None:
    with pytest.raises(ModelProviderError, match="full Open Responses"):
        model_settings({"SILOSAFE_MODEL": "test/model"})


def test_model_provider_reads_key_from_bounded_file(tmp_path) -> None:
    key_file = tmp_path / "model.key"
    key_file.write_text("file-secret\n", encoding="utf-8")
    endpoint, api_key, model, timeout = model_settings(
        {
            "FLWR_MODEL_API_ENDPOINT": "https://models.invalid/v1/responses",
            "FLWR_MODEL_API_KEY_FILE": str(key_file),
            "SILOSAFE_MODEL": "test/model",
        }
    )
    assert endpoint.endswith("/responses")
    assert api_key == "file-secret"
    assert model == "test/model"
    assert timeout == 20.0


def test_two_nodes_can_use_model_extraction(monkeypatch) -> None:
    def fake_model_output(fixture):
        return _candidate(fixture), f"model-for-{fixture['silo_id']}"

    monkeypatch.setattr(client_app, "request_model_output", fake_model_output)
    context = Context(
        run_id=1,
        node_id=0,
        node_config={},
        state=RecordDict(),
        run_config={
            "scenario": "conflict",
            "extraction-mode": "model",
            "runtime-profile": "simulation",
        },
    )
    main(FakeGrid(), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "HOLD"
    assert {
        row["extraction_mode"]
        for row in report["federated_receipt"]["worker_runtime"]
    } == {"model"}


def test_model_failure_fails_closed(monkeypatch) -> None:
    def fail_model_output(_fixture):
        raise ModelProviderError("provider unavailable")

    monkeypatch.setattr(client_app, "request_model_output", fail_model_output)
    context = Context(
        run_id=1,
        node_id=0,
        node_config={},
        state=RecordDict(),
        run_config={
            "scenario": "harmonized",
            "extraction-mode": "model",
            "runtime-profile": "simulation",
        },
    )
    main(FakeGrid(), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "INCOMPLETE"
    assert {
        row["extraction_mode"]
        for row in report["federated_receipt"]["worker_runtime"]
    } == {"model"}


def test_contract_and_gate_sources_are_byte_identical() -> None:
    federated_root = Path(__file__).resolve().parents[1]
    agent_package = federated_root.parent / "agent" / "silo_safe_agent"
    federated_package = federated_root / "silo_safe_federated"
    for name in ("contracts.py", "gate.py"):
        assert (agent_package / name).read_bytes() == (federated_package / name).read_bytes()
