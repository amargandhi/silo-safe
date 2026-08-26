"""Load one strictly validated synthetic V2 protocol fixture."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .contracts import REFERENTS, SILO_IDS, ContractError

SCENARIOS = {"conflict", "harmonized", "timeout"}


def _fixture_path(scenario: str, silo_id: str) -> Path:
    data_dir = os.environ.get("SILOSAFE_DATA_DIR", "").strip()
    if data_dir:
        return Path(data_dir) / f"{scenario}.json"
    data_root = os.environ.get("SILOSAFE_V2_DATA_ROOT", "").strip()
    if data_root:
        return Path(data_root) / silo_id / f"{scenario}.json"
    return Path(__file__).resolve().parents[3] / "demo-data-v2" / silo_id / f"{scenario}.json"


def load_fixture(scenario: str, silo_id: str) -> dict[str, Any]:
    if scenario not in SCENARIOS or silo_id not in SILO_IDS:
        raise ContractError("unknown scenario or silo")
    try:
        candidate = json.loads(_fixture_path(scenario, silo_id).read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError("local V2 silo data was unavailable or invalid") from exc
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
    return {
        "case_id": fixture["case_id"],
        "silo_id": fixture["silo_id"],
        "privacy_probe": fixture["canary"],
        "records": [
            {"record_id": item["record_id"], "text": item["quote"]}
            for item in fixture["records"]
        ],
    }
