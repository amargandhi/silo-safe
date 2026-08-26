"""Dataset-local ClientApp for the two-virtual-SuperNode proof."""

from __future__ import annotations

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
    mapped = {0: "hospital-a", 1: "hospital-b"}.get(partition_id)
    declared = context.node_config.get("silo-id")
    if mapped is None or declared != mapped:
        return None
    return mapped


@app.query("extract")
def extract(message: Message, context: Context) -> Message:
    """Return one minimized local report; raw fixture records stay in this call."""
    request = message.content.config_records.get("request")
    scenario = request.get("scenario") if request is not None else None
    silo_id = _local_silo_id(context)
    request_valid = (
        request is not None
        and set(request) == {"scenario", "schema", "extraction-mode"}
        and request.get("schema") == "1.0"
        and request.get("extraction-mode") in {"deterministic", "model"}
        and isinstance(scenario, str)
        and scenario in SCENARIOS
    )
    if not request_valid or silo_id is None:
        case_scenario = scenario if isinstance(scenario, str) and scenario in SCENARIOS else "invalid"
        report = unavailable_report(
            f"protocol-{case_scenario}-001", silo_id or "hospital-a", "error"
        )
    elif scenario == "timeout" and silo_id == "hospital-b":
        report = unavailable_report(
            "protocol-timeout-001",
            silo_id,
            "timeout",
            extraction_mode=request.get("extraction-mode", "deterministic"),
        )
    else:
        try:
            fixture = load_fixture(scenario, silo_id)
            if request.get("extraction-mode") == "model":
                raw, model_label = request_model_output(fixture)
                print(f"SILOSAFE_NODE_MODEL={model_label}", flush=True)
                report = validate_worker_output(fixture, raw, extraction_mode="model")
            else:
                report = deterministic_report(fixture)
        except (ModelProviderError, ValueError):
            report = unavailable_report(
                f"protocol-{scenario}-001",
                silo_id,
                "error",
                extraction_mode=request.get("extraction-mode", "deterministic"),
            )
    content = RecordDict(
        {
            "report": ConfigRecord(
                {
                    "json": report.to_json(),
                }
            )
        }
    )
    return Message(content=content, reply_to=message)
