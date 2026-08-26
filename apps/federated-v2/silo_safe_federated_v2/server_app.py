"""ServerApp that gathers three minimized reports and runs ClaimGuard + NLI."""

from __future__ import annotations

from typing import Any

from flwr.app import ConfigRecord, Context, Message, RecordDict
from flwr.serverapp import Grid, ServerApp

from .contracts import ContractError, SiloReport, canonical_json
from .fixtures import SCENARIOS
from .gate import evaluate_reports
from .nli import NliUnavailable, load_nli_engine

STATE_KEY = "silo-safe-v2-case"
app = ServerApp()


@app.main()
def main(grid: Grid, context: Context) -> None:
    scenario = context.run_config.get("scenario", "conflict")
    if not isinstance(scenario, str) or scenario not in SCENARIOS:
        raise ValueError("scenario must be conflict, harmonized, or timeout")
    extraction_mode = context.run_config.get("extraction-mode", "deterministic")
    if extraction_mode not in {"deterministic", "model"}:
        raise ValueError("extraction-mode must be deterministic or model")
    runtime_profile = context.run_config.get("runtime-profile", "simulation")
    runtime_claims = {
        "simulation": "three virtual SuperNodes; not a physical isolation claim",
        "container-demo": (
            "declared shared-host three-SuperNode container demo; "
            "read-only mounts verified out of band"
        ),
    }
    if runtime_profile not in runtime_claims:
        raise ValueError("runtime-profile must be simulation or container-demo")
    node_ids = sorted(set(grid.get_node_ids()))[:3]
    messages = [
        Message(
            content=RecordDict(
                {
                    "request": ConfigRecord(
                        {
                            "scenario": scenario,
                            "schema": "2.0",
                            "extraction-mode": extraction_mode,
                        }
                    )
                }
            ),
            message_type="query.extract",
            dst_node_id=node_id,
            group_id=f"silo-safe-v2-{scenario}",
            ttl=55.0,
        )
        for node_id in node_ids
    ]
    replies = list(grid.send_and_receive(messages, timeout=45.0)) if messages else []
    reports: list[SiloReport] = []
    source_nodes: set[int] = set()
    source_silos: set[str] = set()
    worker_runtime: list[dict[str, Any]] = []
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
        if report.silo_id in source_silos:
            continue
        source_nodes.add(source_id)
        source_silos.add(report.silo_id)
        reports.append(report)
        worker_runtime.append(
            {
                "node_id": source_id,
                "silo_id": report.silo_id,
                "extraction_mode": report.extraction_mode,
                "model_label": report.model_label,
            }
        )
    receipt = {
        "requested_node_ids": node_ids,
        "reply_node_ids": sorted(source_nodes),
        "distinct_reply_count": len(source_nodes),
        "runtime_claim": runtime_claims[runtime_profile],
        "worker_runtime": sorted(worker_runtime, key=lambda row: row["silo_id"]),
    }
    try:
        engine = load_nli_engine()
        nli = engine.score
    except NliUnavailable:
        nli = None
    case_report = evaluate_reports(
        reports,
        scenario=scenario,
        nli=nli,
        federated_receipt=receipt,
    )
    context.state.config_records[STATE_KEY] = ConfigRecord(
        {"json": canonical_json(case_report)}
    )
    print("SILOSAFE_CASE_REPORT=" + canonical_json(case_report), flush=True)
