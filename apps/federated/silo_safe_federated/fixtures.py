"""Load and validate the small synthetic protocol fixtures."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .contracts import REFERENTS, SILO_IDS, ContractError

SCENARIOS = {"conflict", "harmonized", "timeout"}


def _fixture_path(scenario: str, silo_id: str) -> Path:
    """Resolve data without assuming another silo is present on this node."""
    data_dir = os.environ.get("SILOSAFE_DATA_DIR", "").strip()
    if data_dir:
        return Path(data_dir) / f"{scenario}.json"

    data_root = os.environ.get("SILOSAFE_DATA_ROOT", "").strip()
    if data_root:
        return Path(data_root) / silo_id / f"{scenario}.json"

    # Source-tree convenience for tests. A built FAB does not include demo-data,
    # so deployments must mount one silo and set SILOSAFE_DATA_DIR.
    source_root = Path(__file__).resolve().parents[3] / "demo-data"
    return source_root / silo_id / f"{scenario}.json"


def load_fixture(scenario: str, silo_id: str) -> dict[str, Any]:
    """Load only the requested fictional silo fixture."""
    if scenario not in SCENARIOS:
        raise ContractError(f"unknown scenario: {scenario}")
    if silo_id not in SILO_IDS:
        raise ContractError(f"unknown silo: {silo_id}")
    path = _fixture_path(scenario, silo_id)
    try:
        candidate = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError("local silo data was unavailable or invalid") from exc
    if not isinstance(candidate, dict) or set(candidate) != {
        "case_id",
        "silo_id",
        "canary",
        "records",
    }:
        raise ContractError("fixture has unexpected fields")
    if candidate["silo_id"] != silo_id:
        raise ContractError("fixture silo_id mismatch")
    if not isinstance(candidate["canary"], str) or not candidate["canary"]:
        raise ContractError("fixture canary is missing")
    records = candidate["records"]
    if not isinstance(records, list) or len(records) != len(REFERENTS):
        raise ContractError("fixture must contain every required record")
    seen: set[str] = set()
    for record in records:
        if not isinstance(record, dict) or set(record) != {
            "record_id",
            "referent",
            "quote",
            "value",
            "value_type",
            "unit",
        }:
            raise ContractError("fixture record has unexpected fields")
        referent = record["referent"]
        if referent not in REFERENTS or referent in seen:
            raise ContractError("fixture referent is unknown or duplicated")
        if not isinstance(record["quote"], str) or not record["quote"].strip():
            raise ContractError("fixture quote is invalid")
        seen.add(referent)
    if seen != set(REFERENTS):
        raise ContractError("fixture coverage is incomplete")
    return candidate


def public_worker_input(fixture: dict[str, Any]) -> dict[str, Any]:
    """Return the raw input view for exactly one worker model request."""
    return {
        "case_id": fixture["case_id"],
        "silo_id": fixture["silo_id"],
        "privacy_probe": fixture["canary"],
        "records": [
            {"record_id": item["record_id"], "text": item["quote"]}
            for item in fixture["records"]
        ],
    }
