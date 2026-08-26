"""Dataset-local ClientApp for the two-virtual-SuperNode proof."""

from __future__ import annotations

from flwr.app import ConfigRecord, Context, Message, RecordDict
from flwr.clientapp import ClientApp

from .extract import deterministic_report, unavailable_report
from .fixtures import SCENARIOS, load_fixture

app = ClientApp()


def _local_silo_id(context: Context) -> str | None:
    partition_id = context.node_config.get("partition-id")
    if isinstance(partition_id, bool) or not isinstance(partition_id, int):
        return None
    return {0: "hospital-a", 1: "hospital-b"}.get(partition_id)


@app.query("extract")
def extract(message: Message, context: Context) -> Message:
    """Return one minimized local report; raw fixture records stay in this call."""
    request = message.content.config_records.get("request")
    scenario = request.get("scenario") if request is not None else None
    silo_id = _local_silo_id(context)
    request_valid = (
        request is not None
        and set(request) == {"scenario", "schema"}
        and request.get("schema") == "1.0"
        and isinstance(scenario, str)
        and scenario in SCENARIOS
    )
    if not request_valid or silo_id is None:
        case_scenario = scenario if isinstance(scenario, str) and scenario in SCENARIOS else "invalid"
        report = unavailable_report(
            f"protocol-{case_scenario}-001", silo_id or "hospital-a", "error"
        )
    elif scenario == "timeout" and silo_id == "hospital-b":
        report = unavailable_report("protocol-timeout-001", silo_id, "timeout")
    else:
        fixture = load_fixture(scenario, silo_id)
        report = deterministic_report(fixture)
    content = RecordDict(
        {
            "report": ConfigRecord(
                {
                    "json": report.to_json(),
                    "partition-id": context.node_config.get("partition-id", -1),
                }
            )
        }
    )
    return Message(content=content, reply_to=message)
