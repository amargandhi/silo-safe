"""Load and validate the small synthetic protocol fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .contracts import REFERENTS, SILO_IDS, ContractError

FIXTURE_DIR = Path(__file__).with_name("fixtures")
SCENARIOS = {"conflict", "harmonized", "timeout"}


def load_fixture(scenario: str, silo_id: str) -> dict[str, Any]:
    """Load only the requested fictional silo fixture."""
    if scenario not in SCENARIOS:
        raise ContractError(f"unknown scenario: {scenario}")
    if silo_id not in SILO_IDS:
        raise ContractError(f"unknown silo: {silo_id}")
    suffix = "a" if silo_id == "hospital-a" else "b"
    path = FIXTURE_DIR / f"{scenario}_{suffix}.json"
    candidate = json.loads(path.read_text(encoding="utf-8"))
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
