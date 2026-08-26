"""Dataset-local ClientApp for one of three V2 SuperNodes."""

from __future__ import annotations

import os

from flwr.app import ConfigRecord, Context, Message, RecordDict
from flwr.clientapp import ClientApp

from .extract import deterministic_report, unavailable_report, validate_worker_output
from .fixtures import SCENARIOS, load_fixture
from .model_provider import ModelProviderError, request_model_output

app = ClientApp()


def _local_silo_id(context: Context) -> str | None:
    partition_id = context.node_config.get("partition-id")
    if isinstance(partition_id, bool) or not isinstance(partition_id, int):
        return None
    mapped = {0: "hospital-a", 1: "hospital-b", 2: "hospital-c"}.get(partition_id)
    declared = context.node_config.get("silo-id")
    if mapped is None or declared != mapped:
        return None
    return mapped


def _configured_label(mode: str) -> str:
    if mode == "deterministic":
        return "deterministic-replay"
    return (os.environ.get("SILOSAFE_MODEL_LABEL", "model-unavailable").strip() or "model-unavailable")[:120]


@app.query("extract")
def extract(message: Message, context: Context) -> Message:
    request = message.content.config_records.get("request")
    scenario = request.get("scenario") if request is not None else None
    silo_id = _local_silo_id(context)
    mode = request.get("extraction-mode") if request is not None else "deterministic"
    request_valid = (
        request is not None
        and set(request) == {"scenario", "schema", "extraction-mode"}
        and request.get("schema") == "2.0"
        and mode in {"deterministic", "model"}
        and isinstance(scenario, str)
        and scenario in SCENARIOS
    )
    fallback_silo = silo_id or "hospital-a"
    if not request_valid or silo_id is None:
        safe_scenario = scenario if isinstance(scenario, str) and scenario in SCENARIOS else "invalid"
        report = unavailable_report(
            f"protocol-v2-{safe_scenario}-001",
            fallback_silo,
            "error",
            extraction_mode=mode if mode in {"deterministic", "model"} else "deterministic",
            model_label=_configured_label(mode),
        )
    elif scenario == "timeout" and silo_id == "hospital-c":
        report = unavailable_report(
            "protocol-v2-timeout-001",
            silo_id,
            "timeout",
            extraction_mode=mode,
            model_label=_configured_label(mode),
        )
    else:
        try:
            fixture = load_fixture(scenario, silo_id)
            if mode == "model":
                raw, model_label = request_model_output(fixture)
                print(f"SILOSAFE_V2_NODE_MODEL={model_label}", flush=True)
                report = validate_worker_output(
                    fixture,
                    raw,
                    extraction_mode="model",
                    model_label=model_label,
                )
            else:
                report = deterministic_report(fixture)
        except (ModelProviderError, ValueError):
            report = unavailable_report(
                f"protocol-v2-{scenario}-001",
                silo_id,
                "error",
                extraction_mode=mode,
                model_label=_configured_label(mode),
            )
    return Message(
        content=RecordDict(
            {"report": ConfigRecord({"json": report.to_json()})}
        ),
        reply_to=message,
    )
