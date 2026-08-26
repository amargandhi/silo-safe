import copy
import json
from pathlib import Path

import httpx
import pytest
from flwr.app import ConfigRecord, Context, Message, RecordDict

from silo_safe_federated_v2 import client_app, server_app
from silo_safe_federated_v2.claim_guard import adapt_reports, resolve
from silo_safe_federated_v2.client_app import extract
from silo_safe_federated_v2.contracts import (
    NLI_REVISION,
    NLI_THRESHOLD,
    ContractError,
    SiloReport,
    case_report_from_json,
    validate_case_report,
    with_report_hash,
)
from silo_safe_federated_v2.extract import deterministic_report
from silo_safe_federated_v2.fixtures import load_fixture
from silo_safe_federated_v2.gate import evaluate_reports
from silo_safe_federated_v2.model_provider import (
    ModelProviderError,
    request_model_output,
)
from silo_safe_federated_v2.server_app import STATE_KEY, main


def semantic_nli(premise: str, hypothesis: str) -> tuple[str, float]:
    left_negated = "not required" in premise.lower()
    right_negated = "not required" in hypothesis.lower()
    if left_negated != right_negated:
        return "contradiction", 0.99
    return "entailment", 0.96


def _reports(scenario: str) -> list[SiloReport]:
    return [
        deterministic_report(load_fixture(scenario, silo_id))
        for silo_id in ("hospital-a", "hospital-b", "hospital-c")
    ]


def _receipt(count: int = 3) -> dict:
    node_ids = [101, 202, 303][:count]
    silo_ids = ["hospital-a", "hospital-b", "hospital-c"][:count]
    return {
        "requested_node_ids": [101, 202, 303],
        "reply_node_ids": node_ids,
        "distinct_reply_count": count,
        "runtime_claim": "three virtual SuperNodes; not a physical isolation claim",
        "worker_runtime": [
            {
                "node_id": node_id,
                "silo_id": silo_id,
                "extraction_mode": "deterministic",
                "model_label": "deterministic-replay",
            }
            for node_id, silo_id in zip(node_ids, silo_ids, strict=True)
        ],
    }


def _evaluate(scenario: str, nli=semantic_nli) -> dict:
    return evaluate_reports(
        _reports(scenario),
        scenario=scenario,
        nli=nli,
        federated_receipt=_receipt(),
    )


def test_conflict_keeps_minority_dissent_visible() -> None:
    result = _evaluate("conflict")
    assert result["verdict"] == "HOLD"
    assert len(result["relations"]) == 21
    assert len(result["issues"]) == 8
    assert result["baseline_receipt"]["collapsed_referents"] == [
        "monitoring_interval",
        "anticoagulant_policy",
        "escalation_authority",
        "escalation_procedure",
    ]
    assert result["baseline_receipt"]["discarded_distinct_value_count"] == 4
    assert result["baseline_receipt"]["retained_conflict_edge_count"] == 8


def test_harmonized_case_is_ready_after_three_nli_pairs() -> None:
    result = _evaluate("harmonized")
    assert result["verdict"] == "READY_FOR_HUMAN_REVIEW"
    assert len(result["agreements"]) == 21
    assert result["issues"] == []
    assert result["nli_receipt"] == {
        "model": "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli",
        "revision": NLI_REVISION,
        "threshold": NLI_THRESHOLD,
        "evaluated_pair_count": 3,
        "status": "ok",
    }


def test_only_free_text_reaches_nli() -> None:
    calls: list[tuple[str, str]] = []

    def observed(premise: str, hypothesis: str):
        calls.append((premise, hypothesis))
        return semantic_nli(premise, hypothesis)

    resolve(_reports("harmonized"), observed)
    assert len(calls) == 3
    assert all("escalation procedure" in premise for premise, _ in calls)


def test_low_confidence_nli_is_undecided_and_hold() -> None:
    result = _evaluate("harmonized", lambda _p, _h: ("entailment", 0.69))
    assert result["verdict"] == "HOLD"
    assert len(result["issues"]) == 3
    assert {item["basis"] for item in result["issues"]} == {"nli:low-confidence"}


def test_neutral_nli_is_undecided_and_hold() -> None:
    result = _evaluate("harmonized", lambda _p, _h: ("neutral", 0.95))
    assert result["verdict"] == "HOLD"
    assert {item["basis"] for item in result["issues"]} == {"nli:neutral"}


def test_unavailable_nli_fails_closed() -> None:
    result = _evaluate("harmonized", None)
    assert result["verdict"] == "INCOMPLETE"
    assert result["relations"] == []
    assert result["nli_receipt"]["status"] == "unavailable"


def test_invalid_nli_label_fails_closed() -> None:
    result = _evaluate("harmonized", lambda _p, _h: ("maybe", 0.99))
    assert result["verdict"] == "INCOMPLETE"
    assert result["relations"] == []


def test_missing_third_report_is_incomplete_without_nli() -> None:
    calls = 0

    def observed(_p: str, _h: str):
        nonlocal calls
        calls += 1
        return "entailment", 0.99

    result = evaluate_reports(
        _reports("harmonized")[:2],
        scenario="harmonized",
        nli=observed,
        federated_receipt=_receipt(2),
    )
    assert result["verdict"] == "INCOMPLETE"
    assert calls == 0


def test_wire_report_contains_no_quotes_or_canaries() -> None:
    reports = _reports("conflict")
    result = _evaluate("conflict")
    wire = json.dumps(result)
    for silo_id in ("hospital-a", "hospital-b", "hospital-c"):
        fixture = load_fixture("conflict", silo_id)
        assert fixture["canary"] not in wire
        for record in fixture["records"]:
            assert record["quote"] not in reports[0].to_json()
            assert record["quote"] not in wire


def test_report_hash_is_not_a_signature_claim() -> None:
    result = _evaluate("conflict")
    assert "not authenticity" in " ".join(result["limitations"])
    assert case_report_from_json(json.dumps(result)) == result


def test_forged_ready_verdict_is_rejected_with_recomputed_hash() -> None:
    forged = copy.deepcopy(_evaluate("conflict"))
    forged["verdict"] = "READY_FOR_HUMAN_REVIEW"
    forged = with_report_hash(forged)
    with pytest.raises(ContractError, match="inconsistent"):
        validate_case_report(forged)


def test_extra_case_field_is_rejected() -> None:
    forged = _evaluate("harmonized") | {"raw_document": "secret"}
    forged = with_report_hash(forged)
    with pytest.raises(ContractError, match="fields must be exactly"):
        validate_case_report(forged)


def test_silo_report_rejects_quote_field() -> None:
    candidate = _reports("conflict")[0].as_dict()
    candidate["claims"][0]["quote"] = "raw"
    with pytest.raises(ContractError):
        SiloReport.from_dict(candidate)


class FakeEngine:
    score = staticmethod(semantic_nli)


class FakeGrid:
    def __init__(self, *, drop_node: int | None = None) -> None:
        self.node_ids = [101, 202, 303]
        self.drop_node = drop_node

    def get_node_ids(self):
        return list(self.node_ids)

    def send_and_receive(self, messages, timeout=None):
        replies = []
        silo_ids = ("hospital-a", "hospital-b", "hospital-c")
        for message in messages:
            node_id = message.metadata.dst_node_id
            if node_id == self.drop_node:
                continue
            partition = self.node_ids.index(node_id)
            context = Context(
                run_id=1,
                node_id=node_id,
                node_config={
                    "partition-id": partition,
                    "num-partitions": 3,
                    "silo-id": silo_ids[partition],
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


def test_serverapp_uses_three_distinct_nodes(monkeypatch) -> None:
    monkeypatch.setattr(server_app, "load_nli_engine", lambda: FakeEngine())
    context = _context("conflict")
    main(FakeGrid(), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "HOLD"
    assert report["federated_receipt"]["distinct_reply_count"] == 3


def test_serverapp_missing_node_is_incomplete(monkeypatch) -> None:
    monkeypatch.setattr(server_app, "load_nli_engine", lambda: FakeEngine())
    context = _context("harmonized")
    main(FakeGrid(drop_node=303), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "INCOMPLETE"


def test_timeout_scenario_is_incomplete(monkeypatch) -> None:
    monkeypatch.setattr(server_app, "load_nli_engine", lambda: FakeEngine())
    context = _context("timeout")
    main(FakeGrid(), context)
    report = json.loads(context.state.config_records[STATE_KEY]["json"])
    assert report["verdict"] == "INCOMPLETE"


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


def test_model_provider_calls_full_endpoint_without_leaking_key() -> None:
    fixture = load_fixture("conflict", "hospital-a")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://models.invalid/v1/responses"
        assert request.headers["authorization"] == "Bearer test-secret"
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

    output, label = request_model_output(
        fixture,
        environment={
            "FLWR_MODEL_API_ENDPOINT": "https://models.invalid/v1/responses",
            "FLWR_MODEL_API_KEY": "test-secret",
            "SILOSAFE_MODEL": "test/model-a",
            "SILOSAFE_MODEL_LABEL": "MiniMax-M3",
        },
        transport=httpx.MockTransport(handler),
    )
    assert json.loads(output)["claims"]
    assert label == "MiniMax-M3"


def test_model_provider_requires_endpoint() -> None:
    with pytest.raises(ModelProviderError):
        request_model_output(
            load_fixture("conflict", "hospital-a"),
            environment={"SILOSAFE_MODEL": "missing-endpoint"},
        )


def test_teammate_source_is_credited() -> None:
    root = Path(__file__).resolve().parents[2]
    text = (root.parent / "ATTRIBUTION.md").read_text("utf-8")
    assert "ClaimGuard" in text
