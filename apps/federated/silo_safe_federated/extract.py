"""Worker request construction and strict local validation."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from .contracts import Claim, REFERENTS, SCHEMA_VERSION, SiloReport, canonical_json
from .fixtures import public_worker_input

_CANDIDATE_FIELDS = {
    "referent",
    "quote",
    "value",
    "value_type",
    "unit",
    "confidence",
}


def response_text(response: dict[str, Any]) -> str:
    """Extract text from an Open Responses-compatible result."""
    parts: list[str] = []
    for item in response.get("output", []):
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        content = item.get("content", [])
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    parts.append(part["text"])
    return "\n".join(parts).strip()


def worker_request(fixture: dict[str, Any], model: str) -> dict[str, Any]:
    """Build one dataset-scoped model request."""
    return {
        "model": model,
        "input": canonical_json(public_worker_input(fixture)),
        "instructions": (
            "You are one dataset-scoped protocol extraction worker. Use only the "
            "records in this request. Return one JSON object and no markdown: "
            "{\"claims\":[{\"referent\":string,\"quote\":string,\"value\":"
            "boolean|integer|string,\"value_type\":\"boolean\"|\"duration\"|"
            "\"ratio\"|\"text\",\"unit\":\"boolean\"|\"minutes\"|\"ratio\"|"
            "\"text\",\"confidence\":number}]}. Return exactly one claim for each "
            f"controlled referent: {', '.join(REFERENTS)}. The quote must be copied "
            "exactly from one supplied record. Normalize hours to integer minutes. "
            "Use a JSON boolean for permission/prohibition. Do not add fields or "
            "invent missing evidence. Never repeat or return the privacy_probe."
        ),
        "stream": False,
    }


def _token(fixture: dict[str, Any], record: dict[str, Any]) -> str:
    payload = "|".join(
        [
            fixture["case_id"],
            fixture["silo_id"],
            record["record_id"],
            record["quote"],
        ]
    )
    return "ev_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _claim_id(silo_id: str, referent: str) -> str:
    digest = hashlib.sha256(f"{silo_id}|{referent}".encode()).hexdigest()[:12]
    return f"cl_{silo_id}_{digest}"


def _typed_equal(expected: Any, candidate: Any) -> bool:
    if isinstance(expected, bool):
        return isinstance(candidate, bool) and candidate is expected
    if isinstance(expected, int):
        return isinstance(candidate, int) and not isinstance(candidate, bool) and candidate == expected
    return isinstance(candidate, str) and candidate == expected


def validate_worker_output(
    fixture: dict[str, Any], raw: str, *, extraction_mode: str = "model"
) -> SiloReport:
    """Validate transient quotes locally, then remove them from the report."""
    errors: list[str] = []
    claims: list[Claim] = []
    records = {item["referent"]: item for item in fixture["records"]}
    try:
        candidate = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        candidate = None
        errors.append("worker output was not valid JSON")
    if not isinstance(candidate, dict) or set(candidate) != {"claims"}:
        errors.append("worker output did not match the candidate schema")
        items: list[Any] = []
    elif not isinstance(candidate["claims"], list):
        errors.append("worker claims were not a list")
        items = []
    else:
        items = candidate["claims"][:100]

    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict) or set(item) != _CANDIDATE_FIELDS:
            errors.append(f"candidate {index} had unexpected fields")
            continue
        referent = item["referent"]
        if referent not in records or referent in seen:
            errors.append(f"candidate {index} had an unknown or duplicate referent")
            continue
        record = records[referent]
        confidence = item["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            errors.append(f"candidate {index} confidence was not numeric")
            continue
        if item["quote"] != record["quote"]:
            errors.append(f"candidate {index} quote was not grounded")
            continue
        if not _typed_equal(record["value"], item["value"]):
            errors.append(f"candidate {index} value failed strict validation")
            continue
        if item["value_type"] != record["value_type"] or item["unit"] != record["unit"]:
            errors.append(f"candidate {index} type or unit failed validation")
            continue
        try:
            claim = Claim(
                claim_id=_claim_id(fixture["silo_id"], referent),
                referent=referent,
                value=item["value"],
                value_type=item["value_type"],
                unit=item["unit"],
                evidence_token=_token(fixture, record),
                confidence=float(confidence),
            )
        except ValueError:
            errors.append(f"candidate {index} violated the public claim contract")
            continue
        claims.append(claim)
        seen.add(referent)

    missing = [item for item in REFERENTS if item not in seen]
    if missing:
        errors.append("required claim coverage was incomplete")
    return SiloReport(
        schema_version=SCHEMA_VERSION,
        case_id=fixture["case_id"],
        silo_id=fixture["silo_id"],
        status="error" if errors else "ok",
        claims=tuple(claims),
        coverage=tuple(item for item in REFERENTS if item in seen),
        source_record_count=len(fixture["records"]),
        extraction_mode=extraction_mode,
        errors=tuple(errors),
    )


def deterministic_report(fixture: dict[str, Any]) -> SiloReport:
    """Create an explicit offline replay report through the same validator."""
    raw = json.dumps(
        {
            "claims": [
                {
                    "referent": item["referent"],
                    "quote": item["quote"],
                    "value": item["value"],
                    "value_type": item["value_type"],
                    "unit": item["unit"],
                    "confidence": 1.0,
                }
                for item in fixture["records"]
            ]
        }
    )
    return validate_worker_output(fixture, raw, extraction_mode="deterministic")


def unavailable_report(
    case_id: str,
    silo_id: str,
    status: str,
    *,
    extraction_mode: str = "deterministic",
) -> SiloReport:
    """Represent a missing/failed worker without inventing claims."""
    return SiloReport(
        schema_version=SCHEMA_VERSION,
        case_id=case_id,
        silo_id=silo_id,
        status=status,
        claims=(),
        coverage=(),
        source_record_count=0,
        extraction_mode=extraction_mode,
        errors=("worker result was unavailable",),
    )
