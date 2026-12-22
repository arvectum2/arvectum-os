"""Inert projection of the existing executor-policy v2, not a second policy.

The caller supplies parsed data from the independently pinned source, never
untrusted policy text as authority. This module loads no file, delegates nothing,
never applies an exception, and cannot admit individual operations.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import Enum
import re
from typing import ClassVar, TYPE_CHECKING

from .execution import GovernedVersionPin
from .identity import Identity
from .security import OrganizationScope

if TYPE_CHECKING:
    from .product_capability_consumption import CapabilityConsumptionRequest
    from .product_contract import ProductContract
    from .reference_fixture_selection import FixtureSelection, HeldFixtureReview


_POLICY_PATH = ".agent/executor-policy.yaml"
_REPOSITORY = "arvectum2/arvectum-os"
_SOURCE_LINKS = (
    ("current_task", ".agent/current-task.yaml"),
    ("execution_queue", ".agent/execution-queue.yaml"),
    ("canonical_roadmap", "docs/roadmap/ROADMAP.md"),
    ("constitution", "docs/constitution/CONSTITUTION.md"),
    ("rfc_index", "docs/rfc/README.md"),
)
_SOURCE_PRECEDENCE = (
    "constitution", "accepted_rfc", "accepted_adr", "approved_governance",
    "product_contract", "implementation", "roadmap", "task_material", "chat_memory",
)


class ExecutorPolicyProjectionError(ValueError):
    """A source is incompatible with the bounded executor-policy projection."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutorPolicySource:
    revision: str
    sha256: str
    path: str = _POLICY_PATH

    def __post_init__(self) -> None:
        if (
            type(self.revision) is not str or not re.fullmatch(r"[0-9a-f]{40}", self.revision)
            or type(self.sha256) is not str or not re.fullmatch(r"[0-9a-f]{64}", self.sha256)
            or self.path != _POLICY_PATH
        ):
            raise ExecutorPolicyProjectionError("exact executor-policy source reference required")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutorFixtureScope:
    organization: OrganizationScope
    operation_name: str
    environment: str = "reference-python-local-fixture"

    def __post_init__(self) -> None:
        if (
            type(self.organization) is not OrganizationScope
            or type(self.operation_name) is not str or not self.operation_name.strip()
            or self.environment != "reference-python-local-fixture"
        ):
            raise ExecutorPolicyProjectionError("only explicit local reference fixture scope is supported")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutorPolicyProjection:
    schema_version: ClassVar[int] = 1
    executor_policy_version: ClassVar[int] = 2
    source: ExecutorPolicySource
    scope: ExecutorFixtureScope
    source_links: tuple[tuple[str, str], ...]
    precedence: tuple[str, ...]
    conditions: tuple[str, ...]
    authority_review_due: date
    fail_closed_mode: str
    exception_refs: tuple[str, ...] = ()


def _section(raw: dict, key: str) -> dict:
    value = raw.get(key)
    if type(value) is not dict:
        raise ExecutorPolicyProjectionError("required executor-policy section missing or malformed")
    return value


def project_executor_policy_v2(
    raw: dict, *, source: ExecutorPolicySource, scope: ExecutorFixtureScope,
) -> ExecutorPolicyProjection:
    """Describe inherited requirements without accessing a source or making a decision."""
    if (
        type(raw) is not dict or type(raw.get("version")) is not int or raw["version"] != 2
        or raw.get("repository") != _REPOSITORY or raw.get("mode") != "roadmap_executor"
        or type(source) is not ExecutorPolicySource or type(scope) is not ExecutorFixtureScope
    ):
        raise ExecutorPolicyProjectionError("unrecognized executor-policy v2 source or scope")
    sources = _section(raw, "sources")
    selection = _section(raw, "selection")
    authority = _section(raw, "company_authority_gate")
    if any(sources.get(name) != path for name, path in _SOURCE_LINKS):
        raise ExecutorPolicyProjectionError("executor-policy source links are not the known references")
    if (
        selection.get("dependencies_must_be_satisfied") is not True
        or selection.get("executor_may_reorder_queue") is not False
        or selection.get("executor_may_change_authority_class") is not False
        or selection.get("executor_may_create_new_priorities") is not False
        or authority.get("required_for_automatic_merge") is not True
        or authority.get("authority_mode") != "AM-4"
        or authority.get("fail_closed_if_authority_missing_unavailable_revoked_superseded_or_review_due") is not True
        or authority.get("fail_closed_mode") != "REVIEW"
        or "precedence" in raw or "exceptions" in raw
    ):
        raise ExecutorPolicyProjectionError("policy is missing a required fence or carries an unsupported exception")
    deadline = authority.get("mandatory_review_deadline")
    try:
        if type(deadline) is not str:
            raise ValueError
        recorded_date = date.fromisoformat(deadline)
        if recorded_date.isoformat() != deadline:
            raise ValueError
    except ValueError as exc:
        raise ExecutorPolicyProjectionError("executor-policy review deadline must be an exact date") from exc

    return ExecutorPolicyProjection(
        source=source, scope=scope, source_links=_SOURCE_LINKS, precedence=_SOURCE_PRECEDENCE,
        conditions=("satisfied-dependencies", "no-reorder", "no-new-priority", "no-authority-escalation",
                    "separate-auto-merge-authority", "review-on-unverified-authority"),
        authority_review_due=recorded_date, fail_closed_mode="REVIEW",
    )

def preflight_executor_fixture(
    candidates: tuple[ProductContract, ...],
    *,
    current_policy: ExecutorPolicyProjection | None,
    independently_held_policy: ExecutorPolicyProjection | None,
    request: CapabilityConsumptionRequest,
    held_review: HeldFixtureReview | None,
    now: datetime,
) -> FixtureSelection:
    """Require matching reviewed fixture scope, then reuse the exact stock gate path.

    The supplied held view must come from separately verified source evidence.
    This comparison does not authenticate the source bytes, decide a Company
    grant or validate all of executor-policy v2. It cannot dispatch the fixture.
    """
    from .product_capability_consumption import CapabilityConsumptionRequest
    from .reference_fixture_selection import FixtureSelection, FixtureSelectionState, select_reference_fixture

    if (
        type(current_policy) is not ExecutorPolicyProjection
        or type(independently_held_policy) is not ExecutorPolicyProjection
        or current_policy != independently_held_policy
        or current_policy.fail_closed_mode != "REVIEW"
        or current_policy.exception_refs != ()
        or type(current_policy.scope) is not ExecutorFixtureScope
        or current_policy.scope.environment != "reference-python-local-fixture"
        or type(request) is not CapabilityConsumptionRequest
        or current_policy.scope.organization != request.organization
        or current_policy.scope.operation_name != request.operation_name
    ):
        return FixtureSelection(FixtureSelectionState.HOLD)
    return select_reference_fixture(candidates, request=request, held=held_review, now=now)

class ExceptionReviewState(str, Enum):
    HOLD = "HOLD"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutorExceptionProposal:
    """Bounded exception proposal, distinct from approval and from the policy view."""

    policy_source: ExecutorPolicySource
    scope: ExecutorFixtureScope
    authority_ref: GovernedVersionPin
    rationale: str
    effective_from: datetime
    expires_at: datetime
    escalation_role: Identity


@dataclass(frozen=True, slots=True)
class ExceptionReview:
    state: ExceptionReviewState
    reason: str
    escalation_role: Identity | None = None


def _canonical_utc(value: datetime) -> bool:
    return type(value) is datetime and value.tzinfo is timezone.utc


def inspect_executor_exception(
    proposal: ExecutorExceptionProposal | None,
    *,
    policy: ExecutorPolicyProjection,
    independently_held_authority: GovernedVersionPin | None,
    now: datetime,
) -> ExceptionReview:
    """Screen for human review only. Even a current match is never approval."""
    if type(proposal) is not ExecutorExceptionProposal:
        return ExceptionReview(ExceptionReviewState.HOLD, "missing-exception")
    if (
        type(policy) is not ExecutorPolicyProjection
        or type(policy.source) is not ExecutorPolicySource
        or type(policy.scope) is not ExecutorFixtureScope
        or type(proposal.policy_source) is not ExecutorPolicySource
        or type(proposal.scope) is not ExecutorFixtureScope
        or proposal.policy_source != policy.source
        or proposal.scope != policy.scope
        or policy.fail_closed_mode != "REVIEW"
        or policy.exception_refs != ()
    ):
        return ExceptionReview(ExceptionReviewState.HOLD, "source-or-scope-mismatch")
    if (
        type(independently_held_authority) is not GovernedVersionPin
        or type(proposal.authority_ref) is not GovernedVersionPin
        or independently_held_authority != proposal.authority_ref
        or proposal.authority_ref.subject_id.scope != policy.scope.organization.organization_id.value
    ):
        return ExceptionReview(ExceptionReviewState.HOLD, "authority-unverified")
    if not (
        _canonical_utc(now) and _canonical_utc(proposal.effective_from)
        and _canonical_utc(proposal.expires_at)
        and proposal.effective_from <= now < proposal.expires_at
    ):
        return ExceptionReview(ExceptionReviewState.HOLD, "exception-outside-effective-window")
    if (
        type(proposal.rationale) is not str or not proposal.rationale.strip()
        or not proposal.rationale.isprintable() or len(proposal.rationale) > 240
        or type(proposal.escalation_role) is not Identity
        or proposal.escalation_role.namespace != "governance-role"
        or proposal.escalation_role.scope != policy.scope.organization.organization_id.value
    ):
        return ExceptionReview(ExceptionReviewState.HOLD, "rationale-or-review-role-unresolved")
    return ExceptionReview(
        ExceptionReviewState.REVIEW_REQUIRED, "separate-authorized-decision-required", proposal.escalation_role,
    )
