#!/usr/bin/env python3
"""Create a bounded /ingest command from a saved V2 federated log."""

from __future__ import annotations

import argparse
import base64
from pathlib import Path
import re
import sys

from silo_safe_agent.v2_contracts import canonical_json, case_report_from_json

MAX_LOG_BYTES = 20_000_000
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
PREFIX = "SILOSAFE_CASE_REPORT="


def prepare_ingest_command(log_text: str) -> str:
    matches: list[str] = []
    for raw_line in log_text.splitlines():
        line = _ANSI.sub("", raw_line)
        if PREFIX not in line:
            continue
        matches.append(line.split(PREFIX, 1)[1].strip())
    if not matches:
        raise ValueError("no SILOSAFE_CASE_REPORT record was found")
    report = case_report_from_json(matches[-1])
    payload = canonical_json(report).encode("utf-8")
    encoded = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    return f"/ingest {encoded}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("log", help="saved federated log, or - for standard input")
    args = parser.parse_args()
    if args.log == "-":
        raw = sys.stdin.buffer.read(MAX_LOG_BYTES + 1)
        if len(raw) > MAX_LOG_BYTES:
            raise SystemExit("log must be no larger than 20 MB")
        try:
            log_text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SystemExit("log must be UTF-8") from exc
    else:
        log_path = Path(args.log)
        if not log_path.is_file() or log_path.stat().st_size > MAX_LOG_BYTES:
            raise SystemExit("log must be a regular file no larger than 20 MB")
        try:
            log_text = log_path.read_text("utf-8")
        except (OSError, UnicodeError) as exc:
            raise SystemExit(str(exc)) from exc
    try:
        command = prepare_ingest_command(log_text)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(command)


if __name__ == "__main__":
    main()
