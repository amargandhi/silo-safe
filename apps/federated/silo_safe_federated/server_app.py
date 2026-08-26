"""ServerApp that gathers exactly two minimized SiloReports."""

from __future__ import annotations

from flwr.app import ConfigRecord, Context, Message, RecordDict
from flwr.serverapp import Grid, ServerApp

from .contracts import (
    ContractError,
    SiloReport,
    canonical_json,
    validate_case_report,
    with_report_hash,
)
from .fixtures import SCENARIOS
from .gate import evaluate_reports

STATE_KEY = "silo-safe-case"
app = ServerApp()


@app.main()
def main(grid: Grid, context: Context) -> None:
    """Send the same extraction request to two nodes and gate their replies."""
    scenario = context.run_config.get("scenario", "conflict")
    if not isinstance(scenario, str) or scenario not in SCENARIOS:
        raise ValueError("scenario must be conflict, harmonized, or timeout")
    extraction_mode = context.run_config.get("extraction-mode", "deterministic")
    if extraction_mode not in {"deterministic", "model"}:
        raise ValueError("extraction-mode must be deterministic or model")
    runtime_profile = context.run_config.get("runtime-profile", "simulation")
    runtime_claims = {
        "simulation": "two virtual SuperNodes; not a physical isolation claim",
        "container-demo": (
            "declared shared-host container demo; read-only mounts verified "
            "out of band"
        ),
    }
    if runtime_profile not in runtime_claims:
        raise ValueError("runtime-profile must be simulation or container-demo")
    node_ids = sorted(set(grid.get_node_ids()))[:2]
    messages = [
        Message(
            content=RecordDict(
                {
                    "request": ConfigRecord(
                        {
                            "scenario": scenario,
                            "schema": "1.0",
                            "extraction-mode": extraction_mode,
                        }
                    )
                }
            ),
            message_type="query.extract",
            dst_node_id=node_id,
            group_id=f"silo-safe-{scenario}",
            ttl=45.0,
        )
        for node_id in node_ids
    ]
    replies = list(grid.send_and_receive(messages, timeout=30.0)) if messages else []
    reports: list[SiloReport] = []
    source_nodes: set[int] = set()
    worker_runtime: list[dict[str, object]] = []
    for reply in replies:
        source_id = reply.metadata.src_node_id
        if source_id in source_nodes or source_id not in node_ids or reply.has_error():
            continue
        record = reply.content.config_records.get("report")
        raw = record.get("json") if record is not None else None
        if not isinstance(raw, str):
            continue
        try:
            report = SiloReport.from_json(raw)
        except ContractError:
            continue
        source_nodes.add(source_id)
        reports.append(report)
        worker_runtime.append(
            {
                "node_id": source_id,
                "silo_id": report.silo_id,
                "extraction_mode": report.extraction_mode,
            }
        )

    case_report = evaluate_reports(reports, scenario=scenario)
    case_report["federated_receipt"] = {
        "requested_node_ids": node_ids,
        "reply_node_ids": sorted(source_nodes),
        "distinct_reply_count": len(source_nodes),
        "runtime_claim": runtime_claims[runtime_profile],
        "worker_runtime": sorted(worker_runtime, key=lambda item: str(item["silo_id"])),
    }
    case_report = with_report_hash(case_report)
    validate_case_report(case_report, allow_federated_receipt=True)
    context.state.config_records[STATE_KEY] = ConfigRecord(
        {"json": canonical_json(case_report)}
    )
    print("SILOSAFE_CASE_REPORT=" + canonical_json(case_report), flush=True)
