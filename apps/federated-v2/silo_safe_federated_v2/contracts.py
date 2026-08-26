"""Strict V2 wire contracts for the three-silo ClaimGuard path."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import combinations
import hashlib
import json
import re
from typing import Any

SCHEMA_VERSION = "2.0"
CASE_POLICY_VERSION = "silo-safe-claimguard/2.0"
CLAIM_MIN_CONFIDENCE = 0.80
NLI_THRESHOLD = 0.70
NLI_MODEL = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"
NLI_REVISION = "6f5cf0a2b59cabb106aca4c287eed12e357e90eb"
SILO_IDS = ("hospital-a", "hospital-b", "hospital-c")
SILO_PAIRS = tuple(combinations(SILO_IDS, 2))
REFERENTS = (
    "monitoring_interval",
    "anticoagulant_policy",
    "escalation_authority",
    "nurse_ratio",
    "specimen_storage",
    "consent_window",
    "escalation_procedure",
)
REFERENT_SPECS: dict[str, dict[str, Any]] = {
    "monitoring_interval": {
        "value_type": "duration",
        "unit": "minutes",
        "comparison": "numeric",
        "minimum": 1,
        "maximum": 10_080,
        "critical": True,
        "resolver": "joint clinical governance",
    },
    "anticoagulant_policy": {
        "value_type": "boolean",
        "unit": "boolean",
        "comparison": "boolean",
        "critical": True,
        "resolver": "joint clinical governance",
    },
    "escalation_authority": {
        "value_type": "text",
        "unit": "text",
        "comparison": "enum",
        "allowed": {"on-call consultant", "duty registrar"},
        "critical": True,
        "resolver": "site governance leads",
    },
    "nurse_ratio": {
        "value_type": "ratio",
        "unit": "ratio",
        "comparison": "enum",
        "pattern": re.compile(r"^[1-9][0-9]?:[1-9][0-9]?$"),
        "critical": False,
        "resolver": "operations leads",
    },
    "specimen_storage": {
        "value_type": "text",
        "unit": "text",
        "comparison": "enum",
        "allowed": {"ambient", "frozen", "refrigerated"},
        "critical": False,
        "resolver": "laboratory leads",
    },
    "consent_window": {
        "value_type": "duration",
        "unit": "minutes",
        "comparison": "numeric",
        "minimum": 1,
        "maximum": 10_080,
        "critical": True,
        "resolver": "research governance",
    },
    "escalation_procedure": {
        "value_type": "text",
        "unit": "text",
        "comparison": "text",
        "critical": True,
        "resolver": "site governance leads",
    },
}
VALUE_TYPES = {"boolean", "duration", "ratio", "text"}
UNITS = {"boolean", "minutes", "ratio", "text"}
RELATIONS = {"CORROBORATES", "CONFLICTS", "UNDECIDED"}
_EVIDENCE_RE = re.compile(r"^ev_[0-9a-f]{16}$")
_CLAIM_RE = re.compile(r"^cl_[a-z0-9-]+_[0-9a-f]{12}$")
_REPORT_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


class ContractError(ValueError):
    """Raised when untrusted data violates a public contract."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _exact_keys(candidate: dict[str, Any], expected: set[str], label: str) -> None:
    if set(candidate) != expected:
        raise ContractError(
            f"{label} fields must be exactly {sorted(expected)}; "
            f"got {sorted(candidate)}"
        )


def _strict_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{label} must be numeric")
    return float(value)


def _validate_typed_value(
    referent: str, value_type: str, unit: str, value: Any
) -> None:
    if referent not in REFERENT_SPECS:
        raise ContractError("unknown referent")
    spec = REFERENT_SPECS[referent]
    if value_type not in VALUE_TYPES or unit not in UNITS:
        raise ContractError("unsupported claim type or unit")
    if value_type != spec["value_type"] or unit != spec["unit"]:
        raise ContractError(
            f"{referent} requires {spec['value_type']}/{spec['unit']}"
        )
    if value_type == "boolean" and not isinstance(value, bool):
        raise ContractError("boolean values must be JSON booleans")
    if value_type == "duration" and (
        isinstance(value, bool) or not isinstance(value, int) or value < 0
    ):
        raise ContractError("duration values must be non-negative integer minutes")
    if value_type in {"ratio", "text"} and (
        not isinstance(value, str) or not value.strip() or len(value) > 320
    ):
        raise ContractError("string claim values must be short and non-empty")
    if "minimum" in spec and not spec["minimum"] <= value <= spec["maximum"]:
        raise ContractError(f"{referent} is outside the allowed range")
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
        if not isinstance(self.claim_id, str) or not _CLAIM_RE.fullmatch(self.claim_id):
            raise ContractError("claim_id is invalid")
        _validate_typed_value(self.referent, self.value_type, self.unit, self.value)
        if not isinstance(self.evidence_token, str) or not _EVIDENCE_RE.fullmatch(
            self.evidence_token
        ):
            raise ContractError("evidence_token is invalid")
        confidence = _strict_number(self.confidence, "confidence")
        if not CLAIM_MIN_CONFIDENCE <= confidence <= 1.0:
            raise ContractError("confidence is outside policy")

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
    model_label: str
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
        if not isinstance(self.model_label, str) or not 1 <= len(self.model_label) <= 120:
            raise ContractError("model_label is invalid")
        if len(self.coverage) != len(set(self.coverage)) or any(
            item not in REFERENTS for item in self.coverage
        ):
            raise ContractError("coverage is invalid")
        if len(self.claims) != len({item.referent for item in self.claims}):
            raise ContractError("claims contain duplicate referents")
        if any(item.referent not in self.coverage for item in self.claims):
            raise ContractError("claims and coverage disagree")
        if len(self.errors) > 20 or any(
            not isinstance(item, str) or not item or len(item) > 200
            for item in self.errors
        ):
            raise ContractError("errors are invalid")
        if self.status == "ok" and self.errors:
            raise ContractError("ok reports cannot contain errors")
        if self.status != "ok" and not self.errors:
            raise ContractError("non-ok reports require an error")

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
            "model_label": self.model_label,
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
                "model_label",
                "errors",
            },
            "SiloReport",
        )
        if not isinstance(candidate["claims"], list):
            raise ContractError("claims must be a list")
        if not isinstance(candidate["coverage"], list) or not all(
            isinstance(item, str) for item in candidate["coverage"]
        ):
            raise ContractError("coverage must be a string list")
        if not isinstance(candidate["errors"], list) or not all(
            isinstance(item, str) for item in candidate["errors"]
        ):
            raise ContractError("errors must be a string list")
        return cls(
            schema_version=candidate["schema_version"],
            case_id=candidate["case_id"],
            silo_id=candidate["silo_id"],
            status=candidate["status"],
            claims=tuple(Claim.from_dict(item) for item in candidate["claims"]),
            coverage=tuple(candidate["coverage"]),
            source_record_count=candidate["source_record_count"],
            extraction_mode=candidate["extraction_mode"],
            model_label=candidate["model_label"],
            errors=tuple(candidate["errors"]),
        )

    @classmethod
    def from_json(cls, raw: str) -> "SiloReport":
        if not isinstance(raw, str) or len(raw) > 50_000:
            raise ContractError("SiloReport JSON is invalid or oversized")
        try:
            candidate = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ContractError("SiloReport is not valid JSON") from exc
        return cls.from_dict(candidate)


def with_report_hash(report: dict[str, Any]) -> dict[str, Any]:
    candidate = dict(report)
    candidate.pop("report_hash", None)
    candidate["report_hash"] = "sha256:" + hashlib.sha256(
        canonical_json(candidate).encode("utf-8")
    ).hexdigest()
    return candidate


def minimized_claim(claim: Claim) -> dict[str, Any]:
    return {
        "claim_id": claim.claim_id,
        "value": claim.value,
        "value_type": claim.value_type,
        "unit": claim.unit,
        "evidence_token": claim.evidence_token,
    }


def _validate_minimized_claim(referent: str, candidate: Any) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ContractError("relation claim must be an object")
    _exact_keys(
        candidate,
        {"claim_id", "value", "value_type", "unit", "evidence_token"},
        "relation claim",
    )
    if not isinstance(candidate["claim_id"], str) or not _CLAIM_RE.fullmatch(
        candidate["claim_id"]
    ):
        raise ContractError("relation claim_id is invalid")
    if not isinstance(candidate["evidence_token"], str) or not _EVIDENCE_RE.fullmatch(
        candidate["evidence_token"]
    ):
        raise ContractError("relation evidence_token is invalid")
    _validate_typed_value(
        referent,
        candidate["value_type"],
        candidate["unit"],
        candidate["value"],
    )
    return candidate


def _validate_relation(candidate: Any) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ContractError("relation must be an object")
    _exact_keys(
        candidate,
        {
            "referent",
            "left_silo",
            "right_silo",
            "relation",
            "basis",
            "critical",
            "resolver",
            "left_claim",
            "right_claim",
            "nli_label",
            "nli_score",
        },
        "relation",
    )
    referent = candidate["referent"]
    if referent not in REFERENT_SPECS:
        raise ContractError("relation referent is invalid")
    pair = (candidate["left_silo"], candidate["right_silo"])
    if pair not in SILO_PAIRS:
        raise ContractError("relation silo pair is invalid or not canonical")
    if candidate["relation"] not in RELATIONS:
        raise ContractError("relation type is invalid")
    spec = REFERENT_SPECS[referent]
    if candidate["critical"] is not spec["critical"]:
        raise ContractError("relation criticality does not match policy")
    if candidate["resolver"] != spec["resolver"]:
        raise ContractError("relation resolver does not match policy")
    left = _validate_minimized_claim(referent, candidate["left_claim"])
    right = _validate_minimized_claim(referent, candidate["right_claim"])

    comparison = spec["comparison"]
    if comparison == "text":
        if candidate["basis"] not in {"nli", "nli:low-confidence", "nli:neutral"}:
            raise ContractError("free-text relations require an NLI basis")
        if candidate["nli_label"] not in {
            "entailment",
            "contradiction",
            "neutral",
        }:
            raise ContractError("NLI label is invalid")
        score = _strict_number(candidate["nli_score"], "NLI score")
        if not 0.0 <= score <= 1.0:
            raise ContractError("NLI score is outside policy")
        if score < NLI_THRESHOLD:
            expected_relation = "UNDECIDED"
            expected_basis = "nli:low-confidence"
        elif candidate["nli_label"] == "contradiction":
            expected_relation = "CONFLICTS"
            expected_basis = "nli"
        elif candidate["nli_label"] == "entailment":
            expected_relation = "CORROBORATES"
            expected_basis = "nli"
        else:
            expected_relation = "UNDECIDED"
            expected_basis = "nli:neutral"
        if (
            candidate["relation"] != expected_relation
            or candidate["basis"] != expected_basis
        ):
            raise ContractError("NLI relation is inconsistent with label and score")
    else:
        if candidate["nli_label"] is not None or candidate["nli_score"] is not None:
            raise ContractError("structural relations cannot carry NLI output")
        if candidate["basis"] != f"structural:{comparison}":
            raise ContractError("structural relation basis is invalid")
        expected_relation = (
            "CORROBORATES" if left["value"] == right["value"] else "CONFLICTS"
        )
        if candidate["relation"] != expected_relation:
            raise ContractError("structural relation conflicts with typed values")
    return candidate


def _validate_string_list(value: Any, label: str, *, limit: int = 30) -> list[str]:
    if not isinstance(value, list) or len(value) > limit or any(
        not isinstance(item, str) or not item or len(item) > 240 for item in value
    ):
        raise ContractError(f"{label} is invalid")
    return value


def validate_case_report(candidate: Any) -> dict[str, Any]:
    """Validate an authoritative V2 report before storage or model use.

    The content hash detects accidental changes; it is deliberately not treated as
    a signature or proof of who produced the report.
    """
    if not isinstance(candidate, dict):
        raise ContractError("CaseReport must be an object")
    _exact_keys(
        candidate,
        {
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
            "nli_receipt",
            "baseline_receipt",
            "federated_receipt",
            "report_hash",
        },
        "CaseReport",
    )
    if candidate["schema_version"] != SCHEMA_VERSION:
        raise ContractError("CaseReport schema_version is invalid")
    if candidate["policy_version"] != CASE_POLICY_VERSION:
        raise ContractError("CaseReport policy_version is stale or invalid")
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
    _validate_string_list(candidate["reasons"], "CaseReport reasons")
    _validate_string_list(candidate["limitations"], "CaseReport limitations")
    if not isinstance(candidate["report_hash"], str) or not _REPORT_HASH_RE.fullmatch(
        candidate["report_hash"]
    ):
        raise ContractError("CaseReport hash is invalid")
    if with_report_hash(candidate)["report_hash"] != candidate["report_hash"]:
        raise ContractError("CaseReport hash does not match its content")

    relations = candidate["relations"]
    agreements = candidate["agreements"]
    issues = candidate["issues"]
    if not all(isinstance(item, list) for item in (relations, agreements, issues)):
        raise ContractError("CaseReport relation groups must be lists")
    checked = [_validate_relation(item) for item in relations]
    relation_keys = [
        (item["referent"], item["left_silo"], item["right_silo"])
        for item in checked
    ]
    if len(relation_keys) != len(set(relation_keys)):
        raise ContractError("CaseReport contains duplicate pairwise relations")
    expected_agreements = [
        item for item in checked if item["relation"] == "CORROBORATES"
    ]
    expected_issues = [
        item for item in checked if item["relation"] != "CORROBORATES"
    ]
    if agreements != expected_agreements or issues != expected_issues:
        raise ContractError("CaseReport relation groups are inconsistent")

    receipts = candidate["silo_receipts"]
    if not isinstance(receipts, list) or len(receipts) > len(SILO_IDS):
        raise ContractError("silo receipts are invalid")
    seen_silos: set[str] = set()
    for receipt in receipts:
        if not isinstance(receipt, dict):
            raise ContractError("silo receipt must be an object")
        _exact_keys(
            receipt,
            {
                "silo_id",
                "status",
                "claim_count",
                "coverage",
                "extraction_mode",
                "model_label",
            },
            "silo receipt",
        )
        silo_id = receipt["silo_id"]
        if silo_id not in SILO_IDS or silo_id in seen_silos:
            raise ContractError("silo receipt identity is invalid")
        if receipt["status"] not in {"ok", "error", "timeout"}:
            raise ContractError("silo receipt status is invalid")
        if isinstance(receipt["claim_count"], bool) or not isinstance(
            receipt["claim_count"], int
        ):
            raise ContractError("silo receipt claim_count is invalid")
        if not 0 <= receipt["claim_count"] <= len(REFERENTS):
            raise ContractError("silo receipt claim_count is outside policy")
        if not isinstance(receipt["coverage"], list) or len(
            receipt["coverage"]
        ) != len(set(receipt["coverage"])) or any(
            item not in REFERENTS for item in receipt["coverage"]
        ):
            raise ContractError("silo receipt coverage is invalid")
        if receipt["claim_count"] != len(receipt["coverage"]):
            raise ContractError("silo receipt claim_count and coverage disagree")
        if receipt["extraction_mode"] not in {"model", "deterministic"}:
            raise ContractError("silo receipt extraction_mode is invalid")
        if not isinstance(receipt["model_label"], str) or not 1 <= len(
            receipt["model_label"]
        ) <= 120:
            raise ContractError("silo receipt model_label is invalid")
        seen_silos.add(silo_id)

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
    if privacy["final_model_input"] != "sanitized V2 CaseReport only":
        raise ContractError("final model input receipt is invalid")
    if isinstance(privacy["withheld_evidence_count"], bool) or not isinstance(
        privacy["withheld_evidence_count"], int
    ):
        raise ContractError("withheld evidence count is invalid")

    nli = candidate["nli_receipt"]
    if not isinstance(nli, dict):
        raise ContractError("NLI receipt must be an object")
    _exact_keys(
        nli,
        {"model", "revision", "threshold", "evaluated_pair_count", "status"},
        "NLI receipt",
    )
    if nli["model"] != NLI_MODEL or nli["revision"] != NLI_REVISION:
        raise ContractError("NLI model identity is invalid")
    if _strict_number(nli["threshold"], "NLI threshold") != NLI_THRESHOLD:
        raise ContractError("NLI threshold is invalid")
    if isinstance(nli["evaluated_pair_count"], bool) or not isinstance(
        nli["evaluated_pair_count"], int
    ) or not 0 <= nli["evaluated_pair_count"] <= len(SILO_PAIRS):
        raise ContractError("NLI evaluated pair count is invalid")
    if nli["status"] not in {"ok", "unavailable", "not-run-incomplete"}:
        raise ContractError("NLI receipt status is invalid")

    baseline = candidate["baseline_receipt"]
    if not isinstance(baseline, dict):
        raise ContractError("baseline receipt must be an object")
    _exact_keys(
        baseline,
        {
            "evaluated_referent_count",
            "collapsed_referents",
            "discarded_distinct_value_count",
            "retained_conflict_edge_count",
        },
        "baseline receipt",
    )
    for key in (
        "evaluated_referent_count",
        "discarded_distinct_value_count",
        "retained_conflict_edge_count",
    ):
        if isinstance(baseline[key], bool) or not isinstance(baseline[key], int):
            raise ContractError("baseline receipt count is invalid")
    collapsed = baseline["collapsed_referents"]
    if not isinstance(collapsed, list) or len(collapsed) != len(set(collapsed)) or any(
        item not in REFERENTS for item in collapsed
    ):
        raise ContractError("baseline collapsed referents are invalid")

    federated = candidate["federated_receipt"]
    if not isinstance(federated, dict):
        raise ContractError("federated receipt must be an object")
    _exact_keys(
        federated,
        {
            "requested_node_ids",
            "reply_node_ids",
            "distinct_reply_count",
            "runtime_claim",
            "worker_runtime",
        },
        "federated receipt",
    )
    for key in ("requested_node_ids", "reply_node_ids"):
        if not isinstance(federated[key], list) or any(
            isinstance(item, bool) or not isinstance(item, int)
            for item in federated[key]
        ):
            raise ContractError("federated node IDs are invalid")
    if federated["distinct_reply_count"] != len(
        set(federated["reply_node_ids"])
    ):
        raise ContractError("federated distinct reply count is invalid")
    if federated["runtime_claim"] not in {
        "three virtual SuperNodes; not a physical isolation claim",
        (
            "declared shared-host three-SuperNode container demo; "
            "read-only mounts verified out of band"
        ),
    }:
        raise ContractError("federated runtime claim is invalid")
    rows = federated["worker_runtime"]
    if not isinstance(rows, list):
        raise ContractError("federated worker runtime must be a list")
    runtime_nodes: set[int] = set()
    runtime_silos: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ContractError("worker runtime row must be an object")
        _exact_keys(
            row,
            {"node_id", "silo_id", "extraction_mode", "model_label"},
            "worker runtime row",
        )
        if isinstance(row["node_id"], bool) or not isinstance(row["node_id"], int):
            raise ContractError("worker runtime node_id is invalid")
        if row["node_id"] in runtime_nodes:
            raise ContractError("worker runtime node_id is duplicated")
        if row["silo_id"] not in SILO_IDS or row["silo_id"] in runtime_silos:
            raise ContractError("worker runtime silo_id is invalid")
        if row["extraction_mode"] not in {"model", "deterministic"}:
            raise ContractError("worker runtime extraction_mode is invalid")
        if not isinstance(row["model_label"], str) or not 1 <= len(
            row["model_label"]
        ) <= 120:
            raise ContractError("worker runtime model_label is invalid")
        runtime_nodes.add(row["node_id"])
        runtime_silos.add(row["silo_id"])
    if runtime_nodes != set(federated["reply_node_ids"]):
        raise ContractError("worker runtime nodes do not match reply nodes")

    complete_receipts = (
        seen_silos == set(SILO_IDS)
        and all(
            receipt["status"] == "ok"
            and receipt["claim_count"] == len(REFERENTS)
            and set(receipt["coverage"]) == set(REFERENTS)
            for receipt in receipts
        )
    )
    complete_relation_keys = {
        (referent, *pair) for referent in REFERENTS for pair in SILO_PAIRS
    }
    complete_relations = set(relation_keys) == complete_relation_keys
    complete_federation = (
        len(federated["requested_node_ids"]) == len(SILO_IDS)
        and len(set(federated["requested_node_ids"])) == len(SILO_IDS)
        and set(federated["reply_node_ids"])
        == set(federated["requested_node_ids"])
        and runtime_silos == set(SILO_IDS)
    )

    if candidate["reasons"]:
        expected_verdict = "INCOMPLETE"
    elif issues:
        expected_verdict = "HOLD"
    else:
        expected_verdict = "READY_FOR_HUMAN_REVIEW"
    if candidate["verdict"] != expected_verdict:
        raise ContractError("CaseReport verdict is inconsistent with its evidence")
    if candidate["verdict"] == "INCOMPLETE":
        if checked or agreements or issues:
            raise ContractError("INCOMPLETE reports cannot carry compared relations")
        if not candidate["reasons"]:
            raise ContractError("INCOMPLETE reports require a reason")
    else:
        if not complete_receipts or not complete_relations or not complete_federation:
            raise ContractError("complete verdicts require three complete node reports")
        if nli["status"] != "ok" or nli["evaluated_pair_count"] != len(SILO_PAIRS):
            raise ContractError("complete verdicts require every NLI pair")
        if privacy["withheld_evidence_count"] != len(SILO_IDS) * len(REFERENTS):
            raise ContractError("complete verdict has invalid withheld evidence count")
    return candidate


def case_report_from_json(raw: str) -> dict[str, Any]:
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 100_000:
        raise ContractError("CaseReport JSON is invalid or oversized")
    try:
        candidate = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError("CaseReport is not valid JSON") from exc
    return validate_case_report(candidate)
