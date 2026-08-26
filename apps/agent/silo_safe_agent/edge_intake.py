"""Optional, fail-closed intake for reduced Jetson OCR events.

The add-on deliberately does not mutate SiloSafe's authoritative fixtures or
CaseReport contract. It accepts one tightly controlled synthetic amendment,
stores only a sanitized audit receipt, and leaves the existing council verdict
unchanged.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from .contracts import ContractError, REFERENT_SPECS, SCHEMA_VERSION, canonical_json

EDGE_MIN_CONFIDENCE = 85.0
EDGE_SOURCE = "jetson-ocr"
EDGE_STATUS_INCOMPLETE = "INCOMPLETE"
EDGE_STATUS_PROPOSED = "PROPOSED_FOR_REVIEW"
MAX_EDGE_JSON_CHARS = 16_000
MAX_OCR_TEXT_CHARS = 8_000

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_CARD_RE = re.compile(
    r"^SYNTHETIC AMENDMENT\s+"
    r"HOSPITAL (?P<silo>[AB])\s+"
    r"MONITORING INTERVAL\s*:\s*(?P<hours>[1-9][0-9]?)\s*HOURS?\s+"
    r"REVIEW REQUIRED$",
    re.IGNORECASE,
)
_EXPECTED_FIELDS = {
    "event_id",
    "device_id",
    "captured_at",
    "device_captured_at",
    "clock_status",
    "text",
    "mean_confidence",
    "low_confidence_words",
    "image_transmitted",
}


def _text_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _base_result(*, raw_hash: str, reason: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "source": EDGE_SOURCE,
        "event_id": "unknown",
        "device_id": "unknown",
        "captured_at": "unknown",
        "status": EDGE_STATUS_INCOMPLETE,
        "reasons": [reason],
        "mean_confidence": None,
        "clock_status": "unknown",
        "image_transmitted": False,
        "proposal": None,
        "ocr_text_hash": raw_hash,
    }


def _candidate_from_json(raw: str) -> dict[str, Any]:
    try:
        candidate = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError("edge receipt is not valid JSON") from exc
    if not isinstance(candidate, dict):
        raise ContractError("edge receipt must be a JSON object")
    if set(candidate) != _EXPECTED_FIELDS:
        raise ContractError("edge receipt fields do not match the bridge contract")
    return candidate


def evaluate_edge_receipt(raw: str) -> dict[str, Any]:
    """Validate an OCR event and return a sanitized deterministic receipt.

    Structural failures become an ``INCOMPLETE`` result so an explicitly enabled
    edge run fails closed instead of falling through to the normal council path.
    The returned value never includes OCR text or low-confidence word content.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise ContractError("agent.edge-receipt must be a non-empty JSON string")
    if len(raw) > MAX_EDGE_JSON_CHARS:
        raise ContractError("edge receipt is oversized")
    raw_hash = _text_hash(raw)
    try:
        candidate = _candidate_from_json(raw)
    except ContractError as exc:
        return _base_result(raw_hash=raw_hash, reason=str(exc))

    event_id = candidate["event_id"]
    device_id = candidate["device_id"]
    captured_at = candidate["captured_at"]
    text = candidate["text"]
    confidence = candidate["mean_confidence"]
    low_words = candidate["low_confidence_words"]
    clock_status = candidate["clock_status"]
    image_transmitted = candidate["image_transmitted"]
    reasons: list[str] = []

    if not isinstance(event_id, str) or _SAFE_ID_RE.fullmatch(event_id) is None:
        reasons.append("event_id is invalid")
        event_id = "unknown"
    if not isinstance(device_id, str) or _SAFE_ID_RE.fullmatch(device_id) is None:
        reasons.append("device_id is invalid")
        device_id = "unknown"
    if not isinstance(captured_at, str) or not 1 <= len(captured_at) <= 128:
        reasons.append("captured_at is invalid")
        captured_at = "unknown"
    if not isinstance(text, str) or not text.strip():
        reasons.append("OCR text is missing")
        text = ""
    elif len(text) > MAX_OCR_TEXT_CHARS:
        reasons.append("OCR text is oversized")
        text = text[:MAX_OCR_TEXT_CHARS]
    if confidence is None:
        reasons.append("OCR confidence is missing")
    elif isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        reasons.append("OCR confidence is not numeric")
        confidence = None
    else:
        confidence = float(confidence)
        if not 0.0 <= confidence <= 100.0:
            reasons.append("OCR confidence is outside 0 to 100")
        elif confidence < EDGE_MIN_CONFIDENCE:
            reasons.append(
                f"mean confidence {confidence:.1f} is below {EDGE_MIN_CONFIDENCE:.1f}"
            )
    if not isinstance(low_words, list) or len(low_words) > 50 or any(
        not isinstance(word, str) or not word or len(word) > 128
        for word in low_words
    ):
        reasons.append("low-confidence word metadata is invalid")
    elif low_words:
        reasons.append("one or more words have low confidence")
    if clock_status != "ok":
        reasons.append("device capture clock was not verified")
    if image_transmitted is not False:
        reasons.append("receipt does not prove that the image stayed local")

    proposal: dict[str, Any] | None = None
    match = _CARD_RE.fullmatch(" ".join(text.strip().split())) if text else None
    if match is None:
        reasons.append("text does not match the controlled synthetic amendment card")
    else:
        minutes = int(match.group("hours")) * 60
        spec = REFERENT_SPECS["monitoring_interval"]
        if not spec["minimum"] <= minutes <= spec["maximum"]:
            reasons.append("monitoring interval is outside policy")
        else:
            proposal = {
                "silo_id": f"hospital-{match.group('silo').lower()}",
                "referent": "monitoring_interval",
                "value": minutes,
                "value_type": "duration",
                "unit": "minutes",
                "authority": "untrusted proposal only",
            }

    status = EDGE_STATUS_INCOMPLETE if reasons else EDGE_STATUS_PROPOSED
    if reasons:
        proposal = None
    return {
        "schema_version": SCHEMA_VERSION,
        "source": EDGE_SOURCE,
        "event_id": event_id,
        "device_id": device_id,
        "captured_at": captured_at,
        "status": status,
        "reasons": reasons,
        "mean_confidence": confidence,
        "clock_status": clock_status if isinstance(clock_status, str) else "unknown",
        "image_transmitted": False,
        "proposal": proposal,
        "ocr_text_hash": _text_hash(text),
    }


def unavailable_edge_receipt(reason: str) -> dict[str, Any]:
    """Return a sanitized fail-closed result when the requested Jetson is absent."""
    if not isinstance(reason, str) or not reason.strip():
        raise ContractError("edge unavailability reason must be non-empty")
    return _base_result(raw_hash=_text_hash(""), reason=reason.strip())


def link_edge_to_case(
    receipt: dict[str, Any], case_report: dict[str, Any]
) -> dict[str, Any]:
    """Describe a proposal's relationship to a completed case without applying it."""
    if receipt.get("status") != EDGE_STATUS_PROPOSED:
        raise ContractError("only accepted edge proposals can be linked to a case")
    proposal = receipt.get("proposal")
    if not isinstance(proposal, dict):
        raise ContractError("accepted edge receipt is missing its proposal")
    relations = case_report.get("relations")
    if not isinstance(relations, list):
        raise ContractError("CaseReport relations are unavailable")
    relation = next(
        (
            item
            for item in relations
            if isinstance(item, dict) and item.get("referent") == proposal["referent"]
        ),
        None,
    )
    if relation is None:
        raise ContractError("proposal referent is not present in the CaseReport")
    target_key = "hospital_a" if proposal["silo_id"] == "hospital-a" else "hospital_b"
    other_key = "hospital_b" if target_key == "hospital_a" else "hospital_a"
    return {
        "event_id": receipt["event_id"],
        "case_id": case_report["case_id"],
        "proposal_status": "NOT_APPLIED",
        "referent": proposal["referent"],
        "target_silo": proposal["silo_id"],
        "target_current_value": relation[target_key]["value"],
        "proposed_value": proposal["value"],
        "other_silo_value": relation[other_key]["value"],
        "would_match_other_silo": proposal["value"] == relation[other_key]["value"],
        "case_verdict": case_report["verdict"],
        "case_verdict_unchanged": True,
    }


def link_edge_to_v2_case(
    receipt: dict[str, Any], case_report: dict[str, Any]
) -> dict[str, Any]:
    """Link one proposal to a validated three-silo report without applying it."""
    if receipt.get("status") != EDGE_STATUS_PROPOSED:
        raise ContractError("only accepted edge proposals can be linked to a case")
    proposal = receipt.get("proposal")
    if not isinstance(proposal, dict):
        raise ContractError("accepted edge receipt is missing its proposal")
    relations = case_report.get("relations")
    if not isinstance(relations, list):
        raise ContractError("V2 CaseReport relations are unavailable")

    referent = proposal.get("referent")
    current_values: dict[str, Any] = {}
    for relation in relations:
        if not isinstance(relation, dict) or relation.get("referent") != referent:
            continue
        for silo_key, claim_key in (
            ("left_silo", "left_claim"),
            ("right_silo", "right_claim"),
        ):
            silo_id = relation.get(silo_key)
            claim = relation.get(claim_key)
            if not isinstance(silo_id, str) or not isinstance(claim, dict):
                raise ContractError("V2 relation shape is invalid")
            value = claim.get("value")
            if silo_id in current_values and current_values[silo_id] != value:
                raise ContractError("V2 report contains inconsistent silo values")
            current_values[silo_id] = value

    expected_silos = {"hospital-a", "hospital-b", "hospital-c"}
    if set(current_values) != expected_silos:
        raise ContractError("proposal referent is incomplete in the V2 CaseReport")
    target_silo = proposal.get("silo_id")
    if target_silo not in expected_silos:
        raise ContractError("proposal target silo is invalid")
    proposed_value = proposal.get("value")
    matching_silos = sorted(
        silo_id
        for silo_id, value in current_values.items()
        if silo_id != target_silo and value == proposed_value
    )
    return {
        "event_id": receipt["event_id"],
        "case_id": case_report["case_id"],
        "source_case_report_hash": case_report["report_hash"],
        "proposal_status": "NOT_APPLIED",
        "referent": referent,
        "target_silo": target_silo,
        "target_current_value": current_values[target_silo],
        "proposed_value": proposed_value,
        "council_current_values": [
            {"silo_id": silo_id, "value": current_values[silo_id]}
            for silo_id in sorted(current_values)
        ],
        "would_match_silos": matching_silos,
        "case_verdict": case_report["verdict"],
        "case_verdict_unchanged": True,
    }


def receipt_json(receipt: dict[str, Any]) -> str:
    """Return deterministic JSON for state, logs, and merge-friendly tests."""
    return canonical_json(receipt)
