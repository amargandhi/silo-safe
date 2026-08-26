import json
from pathlib import Path

from flwr.app import ConfigRecord, Context, Message, RecordDict

from silo_safe_federated.client_app import extract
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
                node_config={"partition-id": partition, "num-partitions": 2},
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
        run_config={"scenario": scenario},
    )


def test_two_distinct_nodes_produce_hold() -> None:
    context = _context("conflict")
    main(FakeGrid(), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "HOLD"
    assert report["federated_receipt"]["distinct_reply_count"] == 2
    assert report["federated_receipt"]["reply_node_ids"] == [101, 202]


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
        node_config={"partition-id": 0, "num-partitions": 2},
        state=RecordDict(),
        run_config={},
    )
    reply = extract(message, context)
    payload = json.loads(reply.content.config_records["report"]["json"])
    assert payload["status"] == "error"
    assert payload["claims"] == []


def test_contract_and_gate_sources_are_byte_identical() -> None:
    federated_root = Path(__file__).resolve().parents[1]
    agent_package = federated_root.parent / "agent" / "silo_safe_agent"
    federated_package = federated_root / "silo_safe_federated"
    for name in ("contracts.py", "gate.py"):
        assert (agent_package / name).read_bytes() == (federated_package / name).read_bytes()
