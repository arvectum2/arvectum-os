"""Pure next-item proposal for a held fictional serial lane; no claim or dispatcher."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .execution import GovernedVersionPin
from .executor_policy_reference import ExecutorPolicyProjection, preflight_executor_fixture
from .governed_execution import GovernedExecutionContext
from .product_capability_consumption import CapabilityConsumptionRequest
from .product_contract import ProductContract
from .reference_fixture_selection import FixtureSelectionState, HeldFixtureReview
from .security import OrganizationScope
from .serial_task_reference import (
    REFERENCE_TASK_SCOPE, REFERENCE_TASK_SEMANTIC, ReferenceTaskStatus, SerialTaskView,
)


class ReferenceQueueAuthority(str, Enum):
    AUTO = "AUTO"
    REVIEW = "REVIEW"
    OWNER = "OWNER"
    HUMAN = "HUMAN"


@dataclass(frozen=True, slots=True)
class SerialQueueCandidate:
    task: SerialTaskView
    priority: int
    authority: ReferenceQueueAuthority


class SerialSelectionState(str, Enum):
    NEXT = "NEXT"
    HOLD = "HOLD"
    EMPTY = "EMPTY"


@dataclass(frozen=True, slots=True)
class SerialSelection:
    state: SerialSelectionState
    reason: str
    task: GovernedVersionPin | None = None


def _hold(reason: str) -> SerialSelection:
    return SerialSelection(SerialSelectionState.HOLD, reason)


def select_next_reference_task(
    candidates: tuple[SerialQueueCandidate, ...],
    *,
    organization: OrganizationScope,
    independently_held_order: tuple[SerialQueueCandidate, ...],
    independently_reviewed_passes: tuple[SerialTaskView, ...],
    current_policy: ExecutorPolicyProjection | None,
    independently_held_policy: ExecutorPolicyProjection | None,
    available_contracts: tuple[ProductContract, ...],
    held_review: HeldFixtureReview | None,
    now: datetime,
) -> SerialSelection:
    """Use independently sourced order, completion and fixture gate inputs.

    A reviewed PASS must come from the exact validated successor, not a view
    supplied merely because a candidate declares PASS. Returning NEXT is not
    a lock, lease, checkpoint update, automation instruction or permission.
    """
    if (
        type(organization) is not OrganizationScope
        or type(candidates) is not tuple or type(independently_held_order) is not tuple
        or type(independently_reviewed_passes) is not tuple
    ):
        return _hold("unverified-lane-input")
    scope = organization.organization_id.value
    if any(
        type(row) is not SerialQueueCandidate or type(row.priority) is not int or row.priority < 1
        or type(row.authority) is not ReferenceQueueAuthority or type(row.task) is not SerialTaskView
        or type(row.task.task) is not GovernedVersionPin or row.task.task.subject_id.scope != scope
        or row.task.task.semantic_type != REFERENCE_TASK_SEMANTIC or row.task.task.authority_scope != REFERENCE_TASK_SCOPE
        for row in candidates
    ):
        return _hold("task-outside-reference-scope")
    if (
        len({row.priority for row in candidates}) != len(candidates)
        or len({row.task.task.subject_id for row in candidates}) != len(candidates)
    ):
        return _hold("ambiguous-priority-or-task")
    ordered = tuple(sorted(candidates, key=lambda row: row.priority))
    if ordered != independently_held_order:
        return _hold("held-order-or-content-mismatch")
    closed_views = tuple(row.task for row in ordered if row.task.status is ReferenceTaskStatus.PASS)
    if tuple(row.task for row in ordered[:len(closed_views)]) != closed_views:
        return _hold("reviewed-pass-outside-serial-prefix")
    if independently_reviewed_passes != closed_views:
        return _hold("declared-pass-not-separately-reviewed")
    if any(row.task.status is ReferenceTaskStatus.IN_PROGRESS for row in ordered):
        return _hold("existing-active-task")

    last_closed = None
    for row in ordered:
        view = row.task
        if view.predecessor_task != last_closed:
            return _hold("exact-predecessor-not-closed")
        if view.status is ReferenceTaskStatus.PASS:
            last_closed = view.task
            continue
        if view.status is not ReferenceTaskStatus.OPEN:
            return _hold("earliest-task-held-or-needs-disposition")
        if row.authority is not ReferenceQueueAuthority.AUTO:
            return _hold("earliest-task-requires-separate-decision")
        if (
            type(held_review) is not HeldFixtureReview
            or type(held_review.request) is not CapabilityConsumptionRequest
            or type(held_review.execution) is not GovernedExecutionContext
            or held_review.request.organization != organization
            or held_review.request.operation_name != view.operation_name
            or view.task not in held_review.execution.material_inputs
        ):
            return _hold("missing-gate-for-exact-task")
        result = preflight_executor_fixture(
            available_contracts, current_policy=current_policy, independently_held_policy=independently_held_policy,
            request=held_review.request, held_review=held_review, now=now,
        )
        if result.state is not FixtureSelectionState.MATCHED:
            return _hold("existing-policy-or-fixture-gate-not-matched")
        return SerialSelection(SerialSelectionState.NEXT, "earliest-reviewed-reference-task", view.task)
    return SerialSelection(SerialSelectionState.EMPTY, "all-reference-tasks-separately-reviewed")
