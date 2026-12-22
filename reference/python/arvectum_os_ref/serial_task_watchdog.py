"""Pure watchdog observation; no scheduler, execution, authority or recovery."""
from datetime import datetime, timedelta, timezone
from enum import Enum

from .serial_task_checkpoint import (
    CheckpointReference,
    CheckpointValidationError,
    verify_reference_checkpoint,
)
from .serial_task_reference import SerialTaskView


class WatchdogSignal(str, Enum):
    OBSERVATIONS_CURRENT = "OBSERVATIONS_CURRENT"
    PROGRESS_INACTIVE = "PROGRESS_INACTIVE"
    CHECKPOINT_STALE = "CHECKPOINT_STALE"
    OBSERVATION_UNKNOWN = "OBSERVATION_UNKNOWN"
    STATE_INCONSISTENT = "STATE_INCONSISTENT"


def _utc(value) -> bool:
    return type(value) is datetime and value.tzinfo is timezone.utc


def observe_reference_watchdog(
    *,
    view: SerialTaskView,
    checkpoint_bytes: bytes | None,
    separately_held_checkpoint: CheckpointReference | None,
    claim_marker: bytes | None,
    separately_held_claim_sha: str | None,
    checkpoint_recorded_at: datetime | None,
    material_progress_observed_at: datetime | None,
    now: datetime,
    stale_after: timedelta | None,
    separately_held_prior: CheckpointReference | None = None,
) -> tuple[WatchdogSignal, ...]:
    """Classify only known fixture observations; times/threshold must be held evidence.

    Times refer to the held packet recording and to its lane's last material
    progress, never to a fresh reread. No status below
    implies a task may restart, close, acquire a lease or change its authority.
    """
    if (
        type(view) is not SerialTaskView
        or checkpoint_bytes is None or claim_marker is None
        or separately_held_checkpoint is None or separately_held_claim_sha is None
        or not _utc(now) or type(stale_after) is not timedelta or stale_after <= timedelta(0)
    ):
        return (WatchdogSignal.OBSERVATION_UNKNOWN,)
    try:
        verify_reference_checkpoint(
            checkpoint_bytes, independently_held_reference=separately_held_checkpoint,
            view=view, claim_marker=claim_marker, independently_held_claim_sha=separately_held_claim_sha,
            independently_held_prior=separately_held_prior,
        )
    except CheckpointValidationError:
        return (WatchdogSignal.STATE_INCONSISTENT,)
    timestamps = (checkpoint_recorded_at, material_progress_observed_at)
    if any(value is not None and (not _utc(value) or value > now) for value in timestamps):
        return (WatchdogSignal.STATE_INCONSISTENT,)

    signals = []
    if checkpoint_recorded_at is not None and now - checkpoint_recorded_at >= stale_after:
        signals.append(WatchdogSignal.CHECKPOINT_STALE)
    if material_progress_observed_at is not None and now - material_progress_observed_at >= stale_after:
        signals.append(WatchdogSignal.PROGRESS_INACTIVE)
    if None in timestamps:
        signals.append(WatchdogSignal.OBSERVATION_UNKNOWN)
    return tuple(signals) or (WatchdogSignal.OBSERVATIONS_CURRENT,)
