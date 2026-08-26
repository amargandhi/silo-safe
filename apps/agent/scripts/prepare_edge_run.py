#!/usr/bin/env python3
"""Prepare a Flower run-config file from one reduced Jetson OCR event."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from silo_safe_agent.edge_intake import evaluate_edge_receipt
from prepare_v2_ingest import MAX_LOG_BYTES, prepare_ingest_command


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("event", type=Path, help="bridge event.json path")
    parser.add_argument("output", type=Path, help="new TOML run-config path")
    parser.add_argument(
        "--scenario",
        choices=("conflict", "harmonized", "timeout"),
        default="conflict",
    )
    parser.add_argument(
        "--extraction-mode", choices=("model", "deterministic"), default="model"
    )
    parser.add_argument(
        "--v2-log",
        help=(
            "completed V2 federated log, or - for standard input; changes agent "
            "input from /run to /ingest"
        ),
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    raw = args.event.read_text(encoding="utf-8").strip()
    receipt = evaluate_edge_receipt(raw)
    mode = "v1-run"
    agent_input = "/run " + args.scenario
    if args.v2_log is not None:
        if args.v2_log == "-":
            raw_log = sys.stdin.buffer.read(MAX_LOG_BYTES + 1)
            if len(raw_log) > MAX_LOG_BYTES:
                raise SystemExit("V2 log must be no larger than 20 MB")
            try:
                log_text = raw_log.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise SystemExit("V2 log must be UTF-8") from exc
        else:
            log_path = Path(args.v2_log)
            if not log_path.is_file() or log_path.stat().st_size > MAX_LOG_BYTES:
                raise SystemExit("V2 log must be a regular file no larger than 20 MB")
            try:
                log_text = log_path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise SystemExit(str(exc)) from exc
        try:
            agent_input = prepare_ingest_command(log_text)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        mode = "v2-ingest"
    agent_input += " --edge-silo"
    if args.output.exists() and not args.force:
        raise SystemExit(f"refusing to overwrite {args.output}; pass --force")
    lines = [
        "[agent]",
        f"input = {json.dumps(agent_input)}",
        f"edge-receipt = {json.dumps(raw, ensure_ascii=True)}",
        "",
    ]
    if mode == "v1-run":
        lines.insert(2, f"extraction-mode = {json.dumps(args.extraction_mode)}")
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(
        json.dumps(
            {
                "prepared": str(args.output),
                "edge_status": receipt["status"],
                "event_id": receipt["event_id"],
                "mode": mode,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
