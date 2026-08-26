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
from .fixtures import SCENARIOS, load_fixture
from .gate import evaluate_reports

STATE_KEY = "silo-safe-case"
DEFAULT_MODEL = "openai/gpt-5.6-sol"

app = AgentApp()


def scenario_from_input(raw: str) -> str | None:
    """Return a scenario only for an explicit run request."""
    normalized = " ".join(raw.strip().lower().split())
    if not normalized.startswith("/run"):
        return None
    parts = normalized.split()
    if len(parts) != 2 or parts[1] not in SCENARIOS:
        raise ValueError("use /run conflict, /run harmonized, or /run timeout")
    return parts[1]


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
        return unavailable_report(fixture["case_id"], fixture["silo_id"], "error")


def _store_report(context: Context, report: dict[str, Any]) -> None:
    validate_case_report(report)
    context.state.config_records[STATE_KEY] = ConfigRecord(
        {"json": canonical_json(report)}
    )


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
    scenario = scenario_from_input(user_text)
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
            fixture_a["case_id"], "hospital-b", "timeout"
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
    agent.responses.create(
        _final_request(
            model=model,
            report=report,
            user_text=user_text,
            follow_up=False,
        )
    )
