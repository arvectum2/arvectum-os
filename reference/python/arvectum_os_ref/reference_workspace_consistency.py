"""SF-103: reconcile reference panes without showing stale or unchecked values."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .canonical import CanonicalRecord
from .execution import GovernedVersionPin
from .governed_execution import GovernedExecutionContext
from .reference_workspace_metrics import (
    HeldWorkspaceMetricsSource, ReferenceWorkspaceMetricsError, project_workspace_reference_metrics,
)
from .reference_workspace_task_view import (
    HeldWorkspaceTaskSource, ReferenceWorkspaceTaskError, project_workspace_reference_task,
)


class ReferencePaneState(str, Enum):
    CURRENT = "CURRENT"
    STALE_AGE = "STALE_AGE"
    STALE_REVISION = "STALE_REVISION"
    UNKNOWN_MISSING = "UNKNOWN_MISSING"
    UNKNOWN_TIME = "UNKNOWN_TIME"
    UNKNOWN_UNVERIFIED = "UNKNOWN_UNVERIFIED"


@dataclass(frozen=True, slots=True)
class HeldWorkspaceReferenceRead:
    task_source: HeldWorkspaceTaskSource
    checkpoint_bytes: bytes
    claim_bytes: bytes
    task_max_age: timedelta
    metrics_source: HeldWorkspaceMetricsSource | None = None
    metrics_max_age: timedelta | None = None


@dataclass(frozen=True, slots=True)
class WorkspaceReferenceRead:
    task_state: ReferencePaneState
    metrics_state: ReferencePaneState
    task_view: bytes | None = None
    metrics_view: bytes | None = None


def _is_utc(at) -> bool:
    return type(at) is datetime and at.utcoffset() == timedelta(0)


def _age_state(now, as_of, max_age) -> ReferencePaneState:
    state = ReferencePaneState
    if not _is_utc(now) or not _is_utc(as_of) or type(max_age) is not timedelta or max_age <= timedelta(0):
        return state.UNKNOWN_TIME
    age = now - as_of
    if age < timedelta(0):
        return state.UNKNOWN_TIME
    return state.CURRENT if age < max_age else state.STALE_AGE


def compare_workspace_reference_views(
    *, current_task: CanonicalRecord | None, task_view: bytes | None, metrics_view: bytes | None,
    held: HeldWorkspaceReferenceRead, evaluated_at: datetime,
) -> WorkspaceReferenceRead:
    """Compare a supposed display with regenerated held fixtures and independent current task bytes."""
    state = ReferencePaneState
    if (
        type(held) is not HeldWorkspaceReferenceRead or type(held.task_source) is not HeldWorkspaceTaskSource
        or type(held.task_source.task) is not CanonicalRecord
    ):
        return WorkspaceReferenceRead(state.UNKNOWN_UNVERIFIED, state.UNKNOWN_UNVERIFIED)
    if current_task is None or task_view is None:
        return WorkspaceReferenceRead(state.UNKNOWN_MISSING, state.UNKNOWN_MISSING)
    source = held.task_source
    if (
        type(current_task) is not CanonicalRecord or current_task.organization != source.task.organization
        or current_task.subject_id != source.task.subject_id or type(task_view) is not bytes
    ):
        return WorkspaceReferenceRead(state.UNKNOWN_UNVERIFIED, state.UNKNOWN_UNVERIFIED)
    if current_task != source.task:
        disposition = (state.STALE_REVISION if current_task.version_id != source.task.version_id
                       else state.UNKNOWN_UNVERIFIED)
        return WorkspaceReferenceRead(disposition, state.UNKNOWN_UNVERIFIED)
    task_state = _age_state(evaluated_at, source.as_of, held.task_max_age)
    if task_state is not state.CURRENT:
        return WorkspaceReferenceRead(task_state, state.UNKNOWN_UNVERIFIED)
    try:
        expected = project_workspace_reference_task(
            task=current_task, policy=source.policy, raw_checkpoint=held.checkpoint_bytes, claim_marker=held.claim_bytes,
            held=source, execution=source.execution, predecessor=source.predecessor, evidence=source.evidence,
        )
    except ReferenceWorkspaceTaskError:
        return WorkspaceReferenceRead(state.UNKNOWN_UNVERIFIED, state.UNKNOWN_UNVERIFIED)
    if task_view != expected:
        return WorkspaceReferenceRead(state.UNKNOWN_UNVERIFIED, state.UNKNOWN_UNVERIFIED)
    metric_source = held.metrics_source
    if metric_source is None or metrics_view is None:
        return WorkspaceReferenceRead(state.CURRENT, state.UNKNOWN_MISSING, task_view)
    if (
        type(metric_source) is not HeldWorkspaceMetricsSource or type(metrics_view) is not bytes
        or metric_source.organization != current_task.organization
        or type(source.execution) is not GovernedExecutionContext
        or metric_source.execution != GovernedVersionPin.from_record(source.execution.record)
        or not _is_utc(metric_source.window_end) or metric_source.window_end > source.as_of
    ):
        return WorkspaceReferenceRead(state.CURRENT, state.UNKNOWN_UNVERIFIED, task_view)
    if metric_source.observation is None:
        return WorkspaceReferenceRead(state.CURRENT, state.UNKNOWN_MISSING, task_view)
    metric_state = _age_state(evaluated_at, metric_source.window_end, held.metrics_max_age)
    if metric_state is not state.CURRENT:
        return WorkspaceReferenceRead(state.CURRENT, metric_state, task_view)
    try:
        expected_metrics = project_workspace_reference_metrics(metric_source.observation, held=metric_source)
    except ReferenceWorkspaceMetricsError:
        return WorkspaceReferenceRead(state.CURRENT, state.UNKNOWN_UNVERIFIED, task_view)
    if metrics_view != expected_metrics:
        return WorkspaceReferenceRead(state.CURRENT, state.UNKNOWN_UNVERIFIED, task_view)
    return WorkspaceReferenceRead(state.CURRENT, state.CURRENT, task_view, metrics_view)
