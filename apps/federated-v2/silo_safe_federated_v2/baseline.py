"""Fair majority-vote baseline over the same sanitized claim ledger."""

from __future__ import annotations

from collections import Counter
from typing import Iterable

from .claim_guard import RelationEdge
from .contracts import REFERENTS, Claim, SiloReport, canonical_json


def _surface(claim: Claim) -> str:
    return canonical_json(
        {"value": claim.value, "value_type": claim.value_type, "unit": claim.unit}
    )


def baseline_receipt(
    reports: Iterable[SiloReport], relations: Iterable[RelationEdge]
) -> dict[str, object]:
    by_referent: dict[str, list[Claim]] = {referent: [] for referent in REFERENTS}
    for report in reports:
        for claim in report.claims:
            by_referent[claim.referent].append(claim)

    collapsed: list[str] = []
    discarded = 0
    evaluated = 0
    for referent in REFERENTS:
        claims = by_referent[referent]
        if not claims:
            continue
        evaluated += 1
        counts = Counter(_surface(claim) for claim in claims)
        if len(counts) > 1:
            collapsed.append(referent)
            discarded += len(counts) - 1
    retained = sum(edge.relation == "CONFLICTS" for edge in relations)
    return {
        "evaluated_referent_count": evaluated,
        "collapsed_referents": collapsed,
        "discarded_distinct_value_count": discarded,
        "retained_conflict_edge_count": retained,
    }
