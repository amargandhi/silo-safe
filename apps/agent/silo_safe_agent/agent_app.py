"""Primary Flower AgentApp orchestration for SiloSafe."""

from __future__ import annotations

import json
from typing import Any

from flwr.agentapp import AgentApp, AgentSession
from flwr.app import ConfigRecord, Context

from .contracts import (
    ContractError,
    SiloReport,
    canonical_json,
    case_report_from_json,
    validate_case_report,
)
from .extract import (
    deterministic_report,
    response_text,
    unavailable_report,
    validate_worker_output,
    worker_request,
)
from .edge_intake import (
    EDGE_STATUS_INCOMPLETE,
    evaluate_edge_receipt,
    link_edge_to_case,
    receipt_json,
    unavailable_edge_receipt,
)
from .fixtures import SCENARIOS, load_fixture
from .gate import evaluate_reports

STATE_KEY = "silo-safe-case"
EDGE_STATE_KEY = "silo-safe-edge-receipt"
EDGE_LINK_STATE_KEY = "silo-safe-edge-case-link"
DEFAULT_MODEL = "openai/gpt-5.6-sol"

app = AgentApp()


def run_request_from_input(raw: str) -> tuple[str, bool] | None:
    """Return the scenario and whether the optional edge silo was requested."""
    normalized = " ".join(raw.strip().lower().split())
    if not normalized.startswith("/run"):
        return None
    parts = normalized.split()
    if (
        len(parts) not in {2, 3}
        or parts[1] not in SCENARIOS
        or (len(parts) == 3 and parts[2] != "--edge-silo")
    ):
        raise ValueError(
            "use /run conflict, /run harmonized, or /run timeout; "
            "append --edge-silo only when requesting the optional Jetson silo"
        )
    return parts[1], len(parts) == 3


def scenario_from_input(raw: str) -> str | None:
    """Return a scenario only for an explicit run request."""
    request = run_request_from_input(raw)
    return request[0] if request is not None else None


def _private_response(
    agent: AgentSession, context: Context, request: dict[str, Any]
) -> dict[str, Any]:
    """Call a worker without retaining its raw request/response in chat history."""
    items_record = context.state.config_records.get("items")
    previous_items = list(items_record.get("json", ())) if items_record else []
    try:
        return agent.responses.create(request)
    finally:
        if items_record is not None:
            items_record["json"] = previous_items
        elif "items" in context.state.config_records:
            del context.state.config_records["items"]


def _run_worker(
    agent: AgentSession,
    context: Context,
    *,
    fixture: dict[str, Any],
    model: str,
    extraction_mode: str,
) -> SiloReport:
    if extraction_mode == "deterministic":
        return deterministic_report(fixture)
    try:
        response = _private_response(agent, context, worker_request(fixture, model))
        return validate_worker_output(fixture, response_text(response))
    except Exception:  # The public report intentionally omits provider internals.
        return unavailable_report(
            fixture["case_id"],
            fixture["silo_id"],
            "error",
            extraction_mode=extraction_mode,
        )


def _store_report(context: Context, report: dict[str, Any]) -> None:
    validate_case_report(report)
    context.state.config_records[STATE_KEY] = ConfigRecord(
        {"json": canonical_json(report)}
    )


def _store_json(context: Context, key: str, value: dict[str, Any]) -> None:
    context.state.config_records[key] = ConfigRecord({"json": canonical_json(value)})


def _edge_final_request(*, model: str, receipt: dict[str, Any]) -> dict[str, Any]:
    """Explain a deterministic edge failure without exposing OCR text."""
    return {
        "model": model,
        "input": canonical_json({"edge_receipt": receipt}),
        "instructions": (
            "You are the SiloSafe edge-intake assistant. Begin with exactly "
            "'INCOMPLETE'. Explain the sanitized receipt reasons briefly and ask "
            "for a rescan or source comparison. The OCR text and camera frame are "
            "unavailable to you. Never authorize an amendment or external action."
        ),
        "stream": True,
    }


def _stored_report(context: Context) -> dict[str, Any] | None:
    record = context.state.config_records.get(STATE_KEY)
    if record is None:
        return None
    raw = record.get("json")
    if not isinstance(raw, str):
        return None
    try:
        return case_report_from_json(raw)
    except ContractError:
        return None


def _final_request(
    *, model: str, report: dict[str, Any], user_text: str, follow_up: bool
) -> dict[str, Any]:
    """Build a final-model request containing no fixture text or worker quote."""
    validate_case_report(report)
    verdict = report["verdict"]
    return {
        "model": model,
        "input": canonical_json(
            {
                "user_request": user_text,
                "case_report": report,
                "mode": "follow-up" if follow_up else "new-analysis",
            }
        ),
        "instructions": (
            f"You are the SiloSafe human-review assistant. Begin with exactly "
            f"'{verdict}'. The deterministic verdict cannot be changed. Explain the "
            "sanitized CaseReport in plain language. Name agreements, conflicts, "
            "missing silos, and the responsible human resolver when relevant. The "
            "raw protocols and exact source sentences are unavailable to you; if "
            "asked for them, say that clearly. Never invent quotes, give clinical "
            "advice, approve a protocol, or claim physical isolation. Keep the answer "
            "brief enough for a live demo."
        ),
        "stream": True,
    }


@app.main()
def main(agent: AgentSession, context: Context) -> None:
    """Run a prepared case or answer from the saved sanitized report."""
    raw = context.run_config.get("agent.input")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("agent.input must be a non-empty string")
    user_text = raw.strip()
    run_request = run_request_from_input(user_text)
    scenario = run_request[0] if run_request is not None else None
    edge_silo_requested = run_request[1] if run_request is not None else False
    stored = _stored_report(context)
    model = context.run_config.get("agent.model", DEFAULT_MODEL)
    if not isinstance(model, str) or not model.strip():
        raise ValueError("agent.model must be a non-empty string")

    if scenario is None:
        if stored is None:
            raise ValueError(
                "start with /run conflict, /run harmonized, or /run timeout"
            )
        agent.responses.create(
            _final_request(
                model=model,
                report=stored,
                user_text=user_text,
                follow_up=True,
            )
        )
        return

    extraction_mode = context.run_config.get("agent.extraction-mode", "model")
    if extraction_mode not in {"model", "deterministic"}:
        raise ValueError("agent.extraction-mode must be model or deterministic")

    edge_receipt: dict[str, Any] | None = None
    raw_edge_receipt = context.run_config.get("agent.edge-receipt", "")
    if raw_edge_receipt and not edge_silo_requested:
        raise ValueError(
            "agent.edge-receipt requires an explicit /run ... --edge-silo request"
        )
    if edge_silo_requested:
        if not isinstance(raw_edge_receipt, str):
            raise ValueError("agent.edge-receipt must be a JSON string")
        edge_receipt = (
            evaluate_edge_receipt(raw_edge_receipt)
            if raw_edge_receipt.strip()
            else unavailable_edge_receipt("optional edge silo returned no receipt")
        )
        _store_json(context, EDGE_STATE_KEY, edge_receipt)
        print("SILOSAFE_EDGE_RECEIPT=" + receipt_json(edge_receipt), flush=True)
        if edge_receipt["status"] == EDGE_STATUS_INCOMPLETE:
            agent.responses.create(_edge_final_request(model=model, receipt=edge_receipt))
            return

    fixture_a = load_fixture(scenario, "hospital-a")
    report_a = _run_worker(
        agent,
        context,
        fixture=fixture_a,
        model=model,
        extraction_mode=extraction_mode,
    )
    if scenario == "timeout":
        report_b = unavailable_report(
            fixture_a["case_id"],
            "hospital-b",
            "timeout",
            extraction_mode=extraction_mode,
        )
    else:
        fixture_b = load_fixture(scenario, "hospital-b")
        report_b = _run_worker(
            agent,
            context,
            fixture=fixture_b,
            model=model,
            extraction_mode=extraction_mode,
        )

    report = evaluate_reports([report_a, report_b], scenario=scenario)
    _store_report(context, report)
    print("SILOSAFE_CASE_REPORT=" + canonical_json(report), flush=True)
    if edge_receipt is not None:
        edge_link = link_edge_to_case(edge_receipt, report)
        _store_json(context, EDGE_LINK_STATE_KEY, edge_link)
        print("SILOSAFE_EDGE_CASE_LINK=" + canonical_json(edge_link), flush=True)
    agent.responses.create(
        _final_request(
            model=model,
            report=report,
            user_text=user_text,
            follow_up=False,
        )
    )
