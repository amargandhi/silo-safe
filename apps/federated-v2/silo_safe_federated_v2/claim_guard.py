"""Conflict-aware comparison adapted from the teammate ClaimGuard prototype.

The public wire ``Claim`` remains unchanged. This module converts validated
claims to an internal comparison view, applies deterministic structure first,
and sends only free-text pairs to the required NLI function.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from .contracts import (
    NLI_THRESHOLD,
    REFERENTS,
    REFERENT_SPECS,
    SILO_PAIRS,
    Claim,
    SiloReport,
)

NliFn = Callable[[str, str], tuple[str, float]]


class NliDecisionError(RuntimeError):
    """Raised when the required NLI engine returns an invalid result."""


@dataclass(frozen=True)
class GuardClaim:
    claim: Claim
    silo_id: str
    comparison_type: str
    surface: str


@dataclass(frozen=True)
class RelationEdge:
    referent: str
    left_silo: str
    right_silo: str
    relation: str
    basis: str
    left: Claim
    right: Claim
    nli_label: str | None = None
    nli_score: float | None = None


def adapt_claim(claim: Claim, silo_id: str) -> GuardClaim:
    """Map the strict wire claim into ClaimGuard's internal typed view."""
    comparison = REFERENT_SPECS[claim.referent]["comparison"]
    if isinstance(claim.value, bool):
        surface = "true" if claim.value else "false"
    else:
        surface = str(claim.value)
    return GuardClaim(
        claim=claim,
        silo_id=silo_id,
        comparison_type=comparison,
        surface=surface,
    )


def adapt_reports(reports: Iterable[SiloReport]) -> dict[tuple[str, str], GuardClaim]:
    ledger: dict[tuple[str, str], GuardClaim] = {}
    for report in reports:
        for claim in report.claims:
            ledger[(report.silo_id, claim.referent)] = adapt_claim(
                claim, report.silo_id
            )
    return ledger


def structural_relation(left: GuardClaim, right: GuardClaim) -> RelationEdge:
    """Compare exact types first and abstain for free prose."""
    if left.claim.referent != right.claim.referent:
        raise ValueError("ClaimGuard pairs must share a referent")
    referent = left.claim.referent
    comparison = left.comparison_type
    if comparison == "text":
        return RelationEdge(
            referent,
            left.silo_id,
            right.silo_id,
            "UNDECIDED",
            "structural:text",
            left.claim,
            right.claim,
        )
    relation = (
        "CORROBORATES"
        if left.claim.value == right.claim.value
        else "CONFLICTS"
    )
    return RelationEdge(
        referent,
        left.silo_id,
        right.silo_id,
        relation,
        f"structural:{comparison}",
        left.claim,
        right.claim,
    )


def _nli_text(claim: GuardClaim) -> str:
    referent = claim.claim.referent.replace("_", " ")
    return f"{referent}: {claim.surface}"


def _resolve_text(edge: RelationEdge, left: GuardClaim, right: GuardClaim, nli: NliFn) -> RelationEdge:
    label, raw_score = nli(_nli_text(left), _nli_text(right))
    normalized = str(label).strip().lower()
    aliases = {
        "entail": "entailment",
        "entails": "entailment",
        "entailment": "entailment",
        "contradict": "contradiction",
        "contradicts": "contradiction",
        "contradiction": "contradiction",
        "neutral": "neutral",
    }
    if normalized not in aliases or isinstance(raw_score, bool) or not isinstance(
        raw_score, (int, float)
    ):
        raise NliDecisionError("required NLI returned an invalid label or score")
    label = aliases[normalized]
    score = float(raw_score)
    if not 0.0 <= score <= 1.0:
        raise NliDecisionError("required NLI score was outside [0, 1]")
    if score < NLI_THRESHOLD:
        relation = "UNDECIDED"
        basis = "nli:low-confidence"
    elif label == "contradiction":
        relation = "CONFLICTS"
        basis = "nli"
    elif label == "entailment":
        relation = "CORROBORATES"
        basis = "nli"
    else:
        relation = "UNDECIDED"
        basis = "nli:neutral"
    return RelationEdge(
        edge.referent,
        edge.left_silo,
        edge.right_silo,
        relation,
        basis,
        edge.left,
        edge.right,
        label,
        score,
    )


def resolve(reports: Iterable[SiloReport], nli: NliFn) -> list[RelationEdge]:
    """Compare every cross-silo pair for every required referent."""
    ledger = adapt_reports(reports)
    edges: list[RelationEdge] = []
    for referent in REFERENTS:
        for left_silo, right_silo in SILO_PAIRS:
            left = ledger[(left_silo, referent)]
            right = ledger[(right_silo, referent)]
            edge = structural_relation(left, right)
            if edge.basis == "structural:text":
                edge = _resolve_text(edge, left, right, nli)
            edges.append(edge)
    return edges
