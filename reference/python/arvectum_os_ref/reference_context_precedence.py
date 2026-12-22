"""SF-072: one pinned fictional clause, no cache/chat ingestion or policy admission."""
from dataclasses import dataclass
from enum import Enum

from .execution import GovernedVersionPin
from .reference_task_context import ReferenceContextCitation, ReferenceContextSourceKind, ReferenceTaskContext


# AGENTS.md architecture precedence; Knowledge/Skills are not rule sources here.
_PRECEDENCE = (
    ReferenceContextSourceKind.CONSTITUTION, ReferenceContextSourceKind.RFC, ReferenceContextSourceKind.ADR,
    ReferenceContextSourceKind.GOVERNANCE, ReferenceContextSourceKind.PRODUCT_CONTRACT,
    ReferenceContextSourceKind.IMPLEMENTATION, ReferenceContextSourceKind.ROADMAP,
    ReferenceContextSourceKind.TASK_MATERIAL,
)


class FixtureClauseValue(str, Enum):
    OFF = "OFF"
    REVIEW_ONLY = "REVIEW_ONLY"


@dataclass(frozen=True, slots=True)
class FixtureClauseClaim:
    citation: ReferenceContextCitation
    value: FixtureClauseValue


class UntrustedContextKind(str, Enum):
    CHAT = "chat"
    CACHE = "cache"


@dataclass(frozen=True, slots=True)
class UntrustedClauseHint:
    kind: UntrustedContextKind
    source: GovernedVersionPin | None
    value: FixtureClauseValue


class ContextConflictState(str, Enum):
    HOLD_UNVERIFIED = "HOLD_UNVERIFIED"
    HOLD_CONFLICT = "HOLD_CONFLICT"
    CURRENT_REFERENCE = "CURRENT_REFERENCE"


class RejectedContextHint(str, Enum):
    UNPINNED = "UNPINNED"
    STALE_OR_FOREIGN = "STALE_OR_FOREIGN"
    CONTRADICTS_REFERENCE = "CONTRADICTS_REFERENCE"
    NONCANONICAL = "NONCANONICAL"


@dataclass(frozen=True, slots=True)
class ReferenceClauseResolution:
    state: ContextConflictState
    governing_citations: tuple[ReferenceContextCitation, ...] = ()
    value: FixtureClauseValue | None = None
    rejected_hints: tuple[RejectedContextHint, ...] = ()


def resolve_fixture_context_clause(
    *, current: ReferenceTaskContext, held: ReferenceTaskContext, requirement: str,
    claims: tuple[FixtureClauseClaim, ...], held_claims: tuple[FixtureClauseClaim, ...],
    hints: tuple[UntrustedClauseHint, ...] = (),
) -> ReferenceClauseResolution:
    """Check one known fictional rule against exact held citation/statement inputs.

    Policy conflict holds: the higher reference remains identifiable but neither
    competing value becomes usable. Chat/cache hints never furnish a rule, even
    if their bytes would agree. Source freshness/applicability and actual policy
    issuer verification are outside this reference projection.
    """
    state = ContextConflictState
    hold = ReferenceClauseResolution(state.HOLD_UNVERIFIED)
    if (
        type(current) is not ReferenceTaskContext or type(held) is not ReferenceTaskContext
        or current != held or type(requirement) is not str
        or type(current.requirements) is not tuple or requirement not in current.requirements
        or type(current.citations) is not tuple or not 1 <= len(current.citations) <= 12
        or not all(
            type(c) is ReferenceContextCitation and type(c.requirement) is str
            and type(c.kind) is ReferenceContextSourceKind and type(c.source) is GovernedVersionPin
            and type(c.clause) is str
            for c in current.citations
        )
        or type(claims) is not tuple or type(held_claims) is not tuple or claims != held_claims
        or not 1 <= len(claims) <= 12 or type(hints) is not tuple or len(hints) > 12
        or not all(
            type(item) is FixtureClauseClaim and type(item.citation) is ReferenceContextCitation
            and type(item.citation.kind) is ReferenceContextSourceKind and type(item.value) is FixtureClauseValue
            and item.citation.requirement == requirement
            for item in claims
        )
        or not all(
            type(hint) is UntrustedClauseHint and type(hint.kind) is UntrustedContextKind
            and (hint.source is None or type(hint.source) is GovernedVersionPin)
            and type(hint.value) is FixtureClauseValue
            for hint in hints
        )
    ):
        return hold
    expected = {c for c in current.citations if c.requirement == requirement and c.kind in _PRECEDENCE}
    if len(expected) != len(claims) or expected != {item.citation for item in claims}:
        return hold
    ranks = {kind: rank for rank, kind in enumerate(_PRECEDENCE)}
    rank = min(ranks[item.citation.kind] for item in claims)
    governing = tuple(item for item in claims if ranks[item.citation.kind] == rank)
    citations = tuple(sorted(
        (item.citation for item in governing),
        key=lambda c: (c.source.version_id.scope, c.source.version_id.namespace, c.source.version_id.value, c.clause),
    ))
    chosen = governing[0].value
    if any(item.value is not chosen for item in claims):
        return ReferenceClauseResolution(state.HOLD_CONFLICT, citations)
    known = {item.citation.source for item in claims}
    rejected = tuple(
        RejectedContextHint.UNPINNED if hint.source is None
        else RejectedContextHint.STALE_OR_FOREIGN if hint.source not in known
        else RejectedContextHint.CONTRADICTS_REFERENCE if hint.value is not chosen
        else RejectedContextHint.NONCANONICAL
        for hint in hints
    )
    return ReferenceClauseResolution(state.CURRENT_REFERENCE, citations, chosen, rejected)
