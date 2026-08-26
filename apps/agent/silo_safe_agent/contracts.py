"""Strict minimized wire contracts shared by both Flower applications."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re
from typing import Any

SCHEMA_VERSION = "1.0"
CASE_POLICY_VERSION = "silo-safe-gate/1.0"
CLAIM_MIN_CONFIDENCE = 0.80
SILO_IDS = ("hospital-a", "hospital-b")
REFERENTS = (
    "monitoring_interval",
    "anticoagulant_policy",
    "escalation_authority",
    "nurse_ratio",
    "specimen_storage",
    "consent_window",
)
VALUE_TYPES = {"boolean", "duration", "ratio", "text"}
UNITS = {"boolean", "minutes", "ratio", "text"}
REFERENT_SPECS: dict[str, dict[str, Any]] = {
    "monitoring_interval": {
        "value_type": "duration",
        "unit": "minutes",
        "minimum": 1,
        "maximum": 10_080,
        "critical": True,
        "resolver": "joint clinical governance",
    },
    "anticoagulant_policy": {
        "value_type": "boolean",
        "unit": "boolean",
        "critical": True,
        "resolver": "joint clinical governance",
    },
    "escalation_authority": {
        "value_type": "text",
        "unit": "text",
        "allowed": {"on-call consultant", "duty registrar"},
        "critical": True,
        "resolver": "site governance leads",
    },
    "nurse_ratio": {
        "value_type": "ratio",
        "unit": "ratio",
        "pattern": re.compile(r"^[1-9][0-9]?:[1-9][0-9]?$"),
        "critical": False,
        "resolver": "operations leads",
    },
    "specimen_storage": {
        "value_type": "text",
        "unit": "text",
        "allowed": {"ambient", "frozen", "refrigerated"},
        "critical": False,
        "resolver": "laboratory leads",
    },
    "consent_window": {
        "value_type": "duration",
        "unit": "minutes",
        "minimum": 1,
        "maximum": 10_080,
        "critical": True,
        "resolver": "research governance",
    },
}
_EVIDENCE_RE = re.compile(r"^ev_[0-9a-f]{16}$")
_CLAIM_RE = re.compile(r"^cl_[a-z0-9-]+_[0-9a-f]{12}$")
_REPORT_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


class ContractError(ValueError):
    """Raised when untrusted data violates a public contract."""


def canonical_json(value: Any) -> str:
    """Serialize deterministically for hashes and public wire records."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _exact_keys(candidate: dict[str, Any], expected: set[str], label: str) -> None:
    actual = set(candidate)
    if actual != expected:
        raise ContractError(
            f"{label} fields must be exactly {sorted(expected)}; got {sorted(actual)}"
        )


def _strict_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{label} must be numeric")
    return float(value)


def _validate_typed_value(
    referent: str, value_type: str, unit: str, value: Any
) -> None:
    spec = REFERENT_SPECS[referent]
    if value_type not in VALUE_TYPES:
        raise ContractError(f"unsupported value_type: {value_type}")
    if unit not in UNITS:
        raise ContractError(f"unsupported unit: {unit}")
    expected_unit = {
        "boolean": "boolean",
        "duration": "minutes",
        "ratio": "ratio",
        "text": "text",
    }[value_type]
    if unit != expected_unit:
        raise ContractError(f"{value_type} values require unit {expected_unit}")
    if value_type != spec["value_type"] or unit != spec["unit"]:
        raise ContractError(f"{referent} requires {spec['value_type']}/{spec['unit']}")
    if value_type == "boolean" and not isinstance(value, bool):
        raise ContractError("boolean values must be JSON booleans")
    if value_type == "duration":
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ContractError("duration values must be non-negative integer minutes")
    if value_type in {"ratio", "text"}:
        if not isinstance(value, str) or not value.strip() or len(value) > 160:
            raise ContractError(f"{value_type} values must be short non-empty strings")
    if "minimum" in spec and not spec["minimum"] <= value <= spec["maximum"]:
        raise ContractError(f"{referent} is outside the allowed numeric range")
    if "allowed" in spec and value not in spec["allowed"]:
        raise ContractError(f"{referent} is outside the controlled vocabulary")
    if "pattern" in spec and not spec["pattern"].fullmatch(value):
        raise ContractError(f"{referent} does not match the required format")


@dataclass(frozen=True)
class Claim:
    claim_id: str
    referent: str
    value: bool | int | str
    value_type: str
    unit: str
    evidence_token: str
    confidence: float

    def __post_init__(self) -> None:
        if not _CLAIM_RE.fullmatch(self.claim_id):
            raise ContractError("claim_id is invalid")
        if self.referent not in REFERENTS:
            raise ContractError(f"unknown referent: {self.referent}")
        _validate_typed_value(self.referent, self.value_type, self.unit, self.value)
        if not _EVIDENCE_RE.fullmatch(self.evidence_token):
            raise ContractError("evidence_token is invalid")
        confidence = _strict_number(self.confidence, "confidence")
        if not CLAIM_MIN_CONFIDENCE <= confidence <= 1.0:
            raise ContractError(
                f"confidence must be between {CLAIM_MIN_CONFIDENCE} and 1"
            )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, candidate: Any) -> "Claim":
        if not isinstance(candidate, dict):
            raise ContractError("claim must be an object")
        _exact_keys(
            candidate,
            {
                "claim_id",
                "referent",
                "value",
                "value_type",
                "unit",
                "evidence_token",
                "confidence",
            },
            "claim",
        )
        return cls(**candidate)


@dataclass(frozen=True)
class SiloReport:
    schema_version: str
    case_id: str
    silo_id: str
    status: str
    claims: tuple[Claim, ...]
    coverage: tuple[str, ...]
    source_record_count: int
    extraction_mode: str
    errors: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ContractError("unsupported SiloReport schema_version")
        if not isinstance(self.case_id, str) or not 1 <= len(self.case_id) <= 96:
            raise ContractError("case_id is invalid")
        if self.silo_id not in SILO_IDS:
            raise ContractError("silo_id is invalid")
        if self.status not in {"ok", "error", "timeout"}:
            raise ContractError("status is invalid")
        if isinstance(self.source_record_count, bool) or not isinstance(
            self.source_record_count, int
        ):
            raise ContractError("source_record_count must be an integer")
        if not 0 <= self.source_record_count <= 100:
            raise ContractError("source_record_count is outside policy")
        if self.extraction_mode not in {"model", "deterministic"}:
            raise ContractError("extraction_mode is invalid")
        if len(self.coverage) != len(set(self.coverage)):
            raise ContractError("coverage contains duplicates")
        if any(item not in REFERENTS for item in self.coverage):
            raise ContractError("coverage contains an unknown referent")
        if len(self.claims) != len({item.referent for item in self.claims}):
            raise ContractError("claims contain duplicate referents")
        if len(self.errors) > 20 or any(
            not isinstance(item, str) or len(item) > 200 for item in self.errors
        ):
            raise ContractError("errors are invalid")
        if self.status == "ok" and self.errors:
            raise ContractError("ok reports cannot contain errors")
        if self.status != "ok" and not self.errors:
            raise ContractError("non-ok reports must contain an error")

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "case_id": self.case_id,
            "silo_id": self.silo_id,
            "status": self.status,
            "claims": [claim.as_dict() for claim in self.claims],
            "coverage": list(self.coverage),
            "source_record_count": self.source_record_count,
            "extraction_mode": self.extraction_mode,
            "errors": list(self.errors),
        }

    def to_json(self) -> str:
        return canonical_json(self.as_dict())

    @classmethod
    def from_dict(cls, candidate: Any) -> "SiloReport":
        if not isinstance(candidate, dict):
            raise ContractError("SiloReport must be an object")
        _exact_keys(
            candidate,
            {
                "schema_version",
                "case_id",
                "silo_id",
                "status",
                "claims",
                "coverage",
                "source_record_count",
                "extraction_mode",
                "errors",
            },
            "SiloReport",
        )
        claims = candidate["claims"]
        coverage = candidate["coverage"]
        errors = candidate["errors"]
        if not isinstance(claims, list):
            raise ContractError("claims must be a list")
        if not isinstance(coverage, list) or not all(
            isinstance(item, str) for item in coverage
        ):
            raise ContractError("coverage must be a string list")
        if not isinstance(errors, list) or not all(
            isinstance(item, str) for item in errors
        ):
            raise ContractError("errors must be a string list")
        return cls(
            schema_version=candidate["schema_version"],
            case_id=candidate["case_id"],
            silo_id=candidate["silo_id"],
            status=candidate["status"],
            claims=tuple(Claim.from_dict(item) for item in claims),
            coverage=tuple(coverage),
            source_record_count=candidate["source_record_count"],
            extraction_mode=candidate["extraction_mode"],
            errors=tuple(errors),
        )

    @classmethod
    def from_json(cls, raw: str) -> "SiloReport":
        if not isinstance(raw, str) or len(raw) > 40_000:
            raise ContractError("SiloReport JSON is invalid or oversized")
        try:
            candidate = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ContractError("SiloReport is not valid JSON") from exc
        return cls.from_dict(candidate)


def with_report_hash(report: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with a content hash covering every other field."""
    candidate = dict(report)
    candidate.pop("report_hash", None)
    candidate["report_hash"] = "sha256:" + hashlib.sha256(
        canonical_json(candidate).encode("utf-8")
    ).hexdigest()
    return candidate


def _validate_relation(candidate: Any) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ContractError("relation must be an object")
    _exact_keys(
        candidate,
        {
            "referent",
            "relation",
            "critical",
            "resolver",
            "hospital_a",
            "hospital_b",
        },
        "relation",
    )
    referent = candidate["referent"]
    if referent not in REFERENT_SPECS:
        raise ContractError("relation referent is invalid")
    spec = REFERENT_SPECS[referent]
    if candidate["relation"] not in {"AGREES", "CONFLICTS", "UNDECIDED"}:
        raise ContractError("relation type is invalid")
    if candidate["critical"] is not spec["critical"]:
        raise ContractError("relation criticality does not match policy")
    if candidate["resolver"] != spec["resolver"]:
        raise ContractError("relation resolver does not match policy")
    for side in ("hospital_a", "hospital_b"):
        claim = candidate[side]
        if not isinstance(claim, dict):
            raise ContractError("relation claim must be an object")
        _exact_keys(
            claim,
            {"claim_id", "value", "value_type", "unit", "evidence_token"},
            "relation claim",
        )
        if not isinstance(claim["claim_id"], str) or not _CLAIM_RE.fullmatch(
            claim["claim_id"]
        ):
            raise ContractError("relation claim_id is invalid")
        if not isinstance(claim["evidence_token"], str) or not _EVIDENCE_RE.fullmatch(
            claim["evidence_token"]
        ):
            raise ContractError("relation evidence_token is invalid")
        _validate_typed_value(
            referent, claim["value_type"], claim["unit"], claim["value"]
        )
    left = candidate["hospital_a"]
    right = candidate["hospital_b"]
    if left["value_type"] != right["value_type"] or left["unit"] != right["unit"]:
        expected_relation = "UNDECIDED"
    elif left["value"] == right["value"]:
        expected_relation = "AGREES"
    else:
        expected_relation = "CONFLICTS"
    if candidate["relation"] != expected_relation:
        raise ContractError("relation type does not match the typed values")
    return candidate


def validate_case_report(
    candidate: Any, *, allow_federated_receipt: bool = False
) -> dict[str, Any]:
    """Strictly validate a sanitized CaseReport before storage or model input."""
    if not isinstance(candidate, dict):
        raise ContractError("CaseReport must be an object")
    fields = {
        "schema_version",
        "case_id",
        "scenario",
        "verdict",
        "reasons",
        "agreements",
        "issues",
        "relations",
        "silo_receipts",
        "privacy_receipt",
        "policy_version",
        "limitations",
        "report_hash",
    }
    if allow_federated_receipt:
        fields.add("federated_receipt")
    _exact_keys(candidate, fields, "CaseReport")
    if candidate["schema_version"] != SCHEMA_VERSION:
        raise ContractError("CaseReport schema_version is invalid")
    if not isinstance(candidate["case_id"], str) or not 1 <= len(
        candidate["case_id"]
    ) <= 96:
        raise ContractError("CaseReport case_id is invalid")
    if candidate["scenario"] not in {"conflict", "harmonized", "timeout"}:
        raise ContractError("CaseReport scenario is invalid")
    if candidate["verdict"] not in {
        "INCOMPLETE",
        "HOLD",
        "READY_FOR_HUMAN_REVIEW",
    }:
        raise ContractError("CaseReport verdict is invalid")
    if candidate["policy_version"] != CASE_POLICY_VERSION:
        raise ContractError("CaseReport policy_version is invalid")
    if not isinstance(candidate["report_hash"], str) or not _REPORT_HASH_RE.fullmatch(
        candidate["report_hash"]
    ):
        raise ContractError("CaseReport hash is invalid")
    if with_report_hash(candidate)["report_hash"] != candidate["report_hash"]:
        raise ContractError("CaseReport hash does not match its content")

    for name in ("reasons", "limitations"):
        values = candidate[name]
        if not isinstance(values, list) or len(values) > 20 or any(
            not isinstance(item, str) or not item or len(item) > 200 for item in values
        ):
            raise ContractError(f"CaseReport {name} are invalid")

    relations = candidate["relations"]
    agreements = candidate["agreements"]
    issues = candidate["issues"]
    if not all(isinstance(item, list) for item in (relations, agreements, issues)):
        raise ContractError("CaseReport relation groups must be lists")
    checked = [_validate_relation(item) for item in relations]
    if len(checked) != len({item["referent"] for item in checked}):
        raise ContractError("CaseReport contains duplicate referents")
    expected_agreements = [item for item in checked if item["relation"] == "AGREES"]
    expected_issues = [item for item in checked if item["relation"] != "AGREES"]
    if agreements != expected_agreements or issues != expected_issues:
        raise ContractError("CaseReport relation groups are inconsistent")

    receipts = candidate["silo_receipts"]
    if not isinstance(receipts, list) or len(receipts) > len(SILO_IDS):
        raise ContractError("CaseReport silo receipts are invalid")
    seen_silos: set[str] = set()
    for receipt in receipts:
        if not isinstance(receipt, dict):
            raise ContractError("silo receipt must be an object")
        _exact_keys(
            receipt,
            {"silo_id", "status", "claim_count", "coverage", "extraction_mode"},
            "silo receipt",
        )
        if receipt["silo_id"] not in SILO_IDS or receipt["silo_id"] in seen_silos:
            raise ContractError("silo receipt identity is invalid")
        if receipt["status"] not in {"ok", "error", "timeout"}:
            raise ContractError("silo receipt status is invalid")
        if isinstance(receipt["claim_count"], bool) or not isinstance(
            receipt["claim_count"], int
        ):
            raise ContractError("silo receipt claim_count is invalid")
        if not 0 <= receipt["claim_count"] <= len(REFERENTS):
            raise ContractError("silo receipt claim_count is outside policy")
        if not isinstance(receipt["coverage"], list) or any(
            item not in REFERENTS for item in receipt["coverage"]
        ):
            raise ContractError("silo receipt coverage is invalid")
        if len(receipt["coverage"]) != len(set(receipt["coverage"])):
            raise ContractError("silo receipt coverage contains duplicates")
        if receipt["claim_count"] != len(receipt["coverage"]):
            raise ContractError("silo receipt claim_count does not match coverage")
        if receipt["extraction_mode"] not in {"model", "deterministic"}:
            raise ContractError("silo receipt extraction_mode is invalid")
        seen_silos.add(receipt["silo_id"])

    privacy = candidate["privacy_receipt"]
    if not isinstance(privacy, dict):
        raise ContractError("privacy receipt must be an object")
    _exact_keys(
        privacy,
        {"raw_fields_forwarded", "withheld_evidence_count", "final_model_input"},
        "privacy receipt",
    )
    if privacy["raw_fields_forwarded"] != []:
        raise ContractError("raw fields cannot be forwarded")
    if privacy["final_model_input"] != "sanitized CaseReport only":
        raise ContractError("final model input receipt is invalid")
    if isinstance(privacy["withheld_evidence_count"], bool) or not isinstance(
        privacy["withheld_evidence_count"], int
    ):
        raise ContractError("withheld evidence count is invalid")

    complete_receipts = (
        seen_silos == set(SILO_IDS)
        and len(receipts) == len(SILO_IDS)
        and all(
            receipt["status"] == "ok"
            and receipt["claim_count"] == len(REFERENTS)
            and set(receipt["coverage"]) == set(REFERENTS)
            for receipt in receipts
        )
    )
    complete_relations = (
        len(checked) == len(REFERENTS)
        and {item["referent"] for item in checked} == set(REFERENTS)
    )

    if candidate["reasons"]:
        expected_verdict = "INCOMPLETE"
    elif issues:
        expected_verdict = "HOLD"
    else:
        expected_verdict = "READY_FOR_HUMAN_REVIEW"
    if candidate["verdict"] != expected_verdict:
        raise ContractError("CaseReport verdict is inconsistent with its evidence")
    if candidate["verdict"] in {"HOLD", "READY_FOR_HUMAN_REVIEW"}:
        if not complete_receipts or not complete_relations:
            raise ContractError("complete verdicts require both complete silo reports")
        if privacy["withheld_evidence_count"] != len(SILO_IDS) * len(REFERENTS):
            raise ContractError("complete verdict has an invalid withheld evidence count")
    else:
        if not candidate["reasons"]:
            raise ContractError("INCOMPLETE reports require at least one reason")
        if checked or agreements or issues:
            raise ContractError("INCOMPLETE reports cannot include compared relations")

    if allow_federated_receipt:
        receipt = candidate["federated_receipt"]
        if not isinstance(receipt, dict):
            raise ContractError("federated receipt must be an object")
        _exact_keys(
            receipt,
            {
                "requested_node_ids",
                "reply_node_ids",
                "distinct_reply_count",
                "runtime_claim",
                "worker_runtime",
            },
            "federated receipt",
        )
        if not all(
            isinstance(ids, list) and all(isinstance(item, int) for item in ids)
            for ids in (receipt["requested_node_ids"], receipt["reply_node_ids"])
        ):
            raise ContractError("federated node IDs are invalid")
        if receipt["distinct_reply_count"] != len(set(receipt["reply_node_ids"])):
            raise ContractError("federated reply count is invalid")
        if receipt["runtime_claim"] not in {
            "two virtual SuperNodes; not a physical isolation claim",
            (
                "declared shared-host container demo; read-only mounts verified "
                "out of band"
            ),
        }:
            raise ContractError("federated runtime claim is invalid")
        runtime_rows = receipt["worker_runtime"]
        if not isinstance(runtime_rows, list):
            raise ContractError("federated worker runtime must be a list")
        runtime_nodes: set[int] = set()
        runtime_silos: set[str] = set()
        for row in runtime_rows:
            if not isinstance(row, dict):
                raise ContractError("federated worker runtime row must be an object")
            _exact_keys(
                row,
                {"node_id", "silo_id", "extraction_mode"},
                "federated worker runtime row",
            )
            if not isinstance(row["node_id"], int) or row["node_id"] in runtime_nodes:
                raise ContractError("federated worker runtime node is invalid")
            if row["silo_id"] not in SILO_IDS or row["silo_id"] in runtime_silos:
                raise ContractError("federated worker runtime silo is invalid")
            if row["extraction_mode"] not in {"model", "deterministic"}:
                raise ContractError("federated worker runtime mode is invalid")
            runtime_nodes.add(row["node_id"])
            runtime_silos.add(row["silo_id"])
        if runtime_nodes != set(receipt["reply_node_ids"]):
            raise ContractError("federated worker runtime nodes do not match replies")
        if candidate["verdict"] in {"HOLD", "READY_FOR_HUMAN_REVIEW"}:
            requested = receipt["requested_node_ids"]
            replied = receipt["reply_node_ids"]
            if (
                len(requested) != len(SILO_IDS)
                or len(set(requested)) != len(SILO_IDS)
                or len(replied) != len(SILO_IDS)
                or set(replied) != set(requested)
            ):
                raise ContractError("complete verdict requires two distinct node replies")
    return candidate


def case_report_from_json(
    raw: str, *, allow_federated_receipt: bool = False
) -> dict[str, Any]:
    if not isinstance(raw, str) or len(raw) > 100_000:
        raise ContractError("CaseReport JSON is invalid or oversized")
    try:
        candidate = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError("CaseReport is not valid JSON") from exc
    return validate_case_report(
        candidate, allow_federated_receipt=allow_federated_receipt
    )
