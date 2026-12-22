"""SF-074: exact effective source observations for one fictional task context."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .canonical_lineage import (
    AmbiguousEffectiveVersionError, CanonicalLineage, CanonicalVersionNotFoundError, NoEffectiveVersionError,
)
from .execution import GovernedVersionPin
from .reference_task_context import ReferenceContextCitation, ReferenceContextSourceKind, ReferenceTaskContext
from .security import OrganizationScope


class ReferenceContextFreshness(str, Enum):
    CURRENT_REFERENCES = "CURRENT_REFERENCES"
    HOLD_UNVERIFIED = "HOLD_UNVERIFIED"
    HOLD_MISSING = "HOLD_MISSING"
    HOLD_REVISION = "HOLD_REVISION"
    HOLD_STALE = "HOLD_STALE"
    HOLD_SCOPE = "HOLD_SCOPE"
    HOLD_AMBIGUOUS = "HOLD_AMBIGUOUS"


@dataclass(frozen=True, slots=True)
class ReferenceContextObservation:
    citation: ReferenceContextCitation
    lineage: CanonicalLineage
    observed_at: datetime
    organization: OrganizationScope
    task: GovernedVersionPin
    execution: GovernedVersionPin
    operation: str


@dataclass(frozen=True, slots=True)
class HeldReferenceContextFreshness:
    """Independently held toy observations and maximum age, not trusted transport or authority."""
    context: ReferenceTaskContext
    observations: tuple[ReferenceContextObservation, ...]
    max_age: timedelta


def _utc(at) -> bool:
    return type(at) is datetime and at.utcoffset() == timedelta(0)


def check_reference_context_freshness(
    *, context: ReferenceTaskContext, observations: tuple[ReferenceContextObservation, ...],
    held: HeldReferenceContextFreshness, evaluated_at: datetime,
) -> ReferenceContextFreshness:
    """Use stock canonical effective resolution without fetching or replacing a version."""
    outcome = ReferenceContextFreshness
    if (
        type(context) is not ReferenceTaskContext or type(held) is not HeldReferenceContextFreshness
        or context != held.context or type(context.citations) is not tuple
        or not 1 <= len(context.citations) <= 12
        or type(observations) is not tuple or type(held.observations) is not tuple
        or len(observations) > 12 or observations != held.observations or not _utc(evaluated_at)
        or type(held.max_age) is not timedelta or held.max_age <= timedelta(0)
        or not all(type(c) is ReferenceContextCitation and type(c.source) is GovernedVersionPin
                   and type(c.kind) is ReferenceContextSourceKind and type(c.requirement) is str
                   and type(c.clause) is str for c in context.citations)
        or len(set(context.citations)) != len(context.citations)
    ):
        return outcome.HOLD_UNVERIFIED
    seen = set()
    for item in observations:
        if (
            type(item) is not ReferenceContextObservation or type(item.lineage) is not CanonicalLineage
            or type(item.citation) is not ReferenceContextCitation
            or item.citation not in context.citations or not _utc(item.observed_at)
        ):
            return outcome.HOLD_UNVERIFIED
        if item.citation in seen:
            return outcome.HOLD_AMBIGUOUS
        seen.add(item.citation)
        if (
            item.organization != context.organization or item.task != context.task
            or item.execution != context.execution or item.operation != context.operation
        ):
            return outcome.HOLD_SCOPE
        if not timedelta(0) <= evaluated_at - item.observed_at < held.max_age:
            return outcome.HOLD_STALE
        try:
            cited = item.lineage.resolve_version(item.citation.source.version_id)
            effective = item.lineage.resolve_effective(at=evaluated_at)
            observed = item.lineage.resolve_effective(at=item.observed_at)
        except CanonicalVersionNotFoundError:
            return outcome.HOLD_REVISION
        except AmbiguousEffectiveVersionError:
            return outcome.HOLD_AMBIGUOUS
        except NoEffectiveVersionError:
            return outcome.HOLD_STALE
        if cited.organization != context.organization or effective.organization != context.organization:
            return outcome.HOLD_SCOPE
        if GovernedVersionPin.from_record(cited) != item.citation.source or cited != effective or cited != observed:
            return outcome.HOLD_REVISION
        if cited.created_at > item.observed_at:
            return outcome.HOLD_STALE
    if seen != set(context.citations):
        return outcome.HOLD_MISSING
    return outcome.CURRENT_REFERENCES
