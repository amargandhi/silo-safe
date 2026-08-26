#!/usr/bin/env python3
"""Prepare a Flower run-config file from one reduced Jetson OCR event."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from silo_safe_agent.edge_intake import evaluate_edge_receipt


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
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    raw = args.event.read_text(encoding="utf-8").strip()
    receipt = evaluate_edge_receipt(raw)
    if args.output.exists() and not args.force:
        raise SystemExit(f"refusing to overwrite {args.output}; pass --force")
    lines = [
        "[agent]",
        f"input = {json.dumps('/run ' + args.scenario + ' --edge-silo')}",
        f"extraction-mode = {json.dumps(args.extraction_mode)}",
        f"edge-receipt = {json.dumps(raw, ensure_ascii=True)}",
        "",
    ]
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(
        json.dumps(
            {
                "prepared": str(args.output),
                "edge_status": receipt["status"],
                "event_id": receipt["event_id"],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
