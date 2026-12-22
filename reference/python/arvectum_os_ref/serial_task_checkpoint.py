"""Immutable reference checkpoint packet; no writer, release, or resume action."""
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
import re

from .execution import GovernedVersionPin
from .serial_task_claim import reference_claim_bytes
from .serial_task_reference import ReferenceTaskStatus, SerialTaskView, identity_token


class CheckpointValidationError(ValueError):
    """The reference checkpoint cannot be used as verified evidence."""


class CheckpointNextAction(str, Enum):
    VERIFY_EVIDENCE = "VERIFY_EVIDENCE"
    AWAIT_REVIEW = "AWAIT_REVIEW"


@dataclass(frozen=True, slots=True)
class CheckpointReference:
    task: GovernedVersionPin
    generation: int
    sha256: str


@dataclass(frozen=True, slots=True)
class CheckpointPacket:
    reference: CheckpointReference
    body: bytes


def _digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _sha(value) -> bool:
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _pin(pin: GovernedVersionPin) -> tuple:
    return (identity_token(pin.subject_id), identity_token(pin.version_id),
            pin.semantic_type, pin.authority_scope, pin.lifecycle_status)


def prepare_reference_checkpoint(
    *,
    view: SerialTaskView,
    independently_held_task: GovernedVersionPin,
    claim_marker: bytes,
    independently_held_claim_sha: str,
    next_action: CheckpointNextAction,
    blocker: str | None,
    independently_held_prior: CheckpointReference | None = None,
) -> CheckpointPacket:
    """Describe an existing exact reference attempt; never treat a receipt as authority."""
    if (
        type(view) is not SerialTaskView or type(independently_held_task) is not GovernedVersionPin
        or view.task != independently_held_task or type(claim_marker) is not bytes
        or not _sha(independently_held_claim_sha) or len(claim_marker) > 4096
        or _digest(claim_marker) != independently_held_claim_sha
        or claim_marker != reference_claim_bytes(independently_held_task)
    ):
        raise CheckpointValidationError("checkpoint requires the exact held task and claim marker")
    if (
        type(view.status) is not ReferenceTaskStatus
        or view.status.value != independently_held_task.lifecycle_status
        or view.status not in (ReferenceTaskStatus.OPEN, ReferenceTaskStatus.IN_PROGRESS, ReferenceTaskStatus.BLOCKED)
        or type(view.operation_name) is not str or not view.operation_name.strip()
        or (view.execution is not None and (type(view.execution) is not GovernedVersionPin
                                           or view.execution.version_id.scope != view.task.version_id.scope))
        or type(view.evidence) is not tuple
        or any(type(pin) is not GovernedVersionPin or pin.version_id.scope != view.task.version_id.scope
               for pin in view.evidence)
    ):
        raise CheckpointValidationError("checkpoint needs a nonterminal task and exact scoped evidence references")
    if type(next_action) is not CheckpointNextAction:
        raise CheckpointValidationError("checkpoint next action must be a known reference action")
    if next_action is CheckpointNextAction.AWAIT_REVIEW:
        if type(blocker) is not str or not blocker.strip() or not blocker.isprintable() or len(blocker) > 240:
            raise CheckpointValidationError("a review checkpoint needs its explicit bounded blocker")
    elif blocker is not None or view.status is ReferenceTaskStatus.BLOCKED:
        raise CheckpointValidationError("a blocked reference action cannot continue verification")
    if independently_held_prior is None:
        generation, prior_sha = 1, None
    else:
        prior = independently_held_prior
        if (
            type(prior) is not CheckpointReference or prior.task != view.task
            or type(prior.generation) is not int or not 1 <= prior.generation < 9999 or not _sha(prior.sha256)
        ):
            raise CheckpointValidationError("checkpoint must extend an exact same-task prior reference")
        generation, prior_sha = prior.generation + 1, prior.sha256
    raw = (json.dumps({
        "schema": "reference-serial-checkpoint/1",
        "task": _pin(view.task), "status": view.status.value, "generation": generation,
        "operation": view.operation_name, "execution": _pin(view.execution) if view.execution else None,
        "prior_sha256": prior_sha, "claim_sha256": independently_held_claim_sha,
        "evidence": tuple(_pin(pin) for pin in view.evidence),
        "next_action": next_action.value, "blocker": blocker,
    }, separators=(",", ":"), sort_keys=True) + "\n").encode("ascii")
    if len(raw) > 8192:
        raise CheckpointValidationError("checkpoint exceeds reference packet size")
    return CheckpointPacket(CheckpointReference(view.task, generation, _digest(raw)), raw)


def verify_reference_checkpoint(
    raw: bytes, *,
    independently_held_reference: CheckpointReference,
    view: SerialTaskView,
    claim_marker: bytes,
    independently_held_claim_sha: str,
    independently_held_prior: CheckpointReference | None = None,
) -> CheckpointPacket:
    """Check exact bytes, schema and prior digest against a separately held reference."""
    if (
        type(raw) is not bytes or len(raw) > 8192 or type(independently_held_reference) is not CheckpointReference
        or type(independently_held_reference.generation) is not int
        or not 1 <= independently_held_reference.generation <= 9999
        or not _sha(independently_held_reference.sha256) or _digest(raw) != independently_held_reference.sha256
    ):
        raise CheckpointValidationError("checkpoint bytes do not match the held reference")
    try:
        payload = json.loads(raw)
        if type(payload) is not dict:
            raise ValueError
        action = CheckpointNextAction(payload["next_action"])
        blocker = payload["blocker"]
    except (KeyError, ValueError, TypeError, RecursionError) as exc:
        raise CheckpointValidationError("checkpoint packet schema is invalid") from exc
    expected = prepare_reference_checkpoint(
        view=view, independently_held_task=independently_held_reference.task,
        claim_marker=claim_marker, independently_held_claim_sha=independently_held_claim_sha,
        next_action=action, blocker=blocker, independently_held_prior=independently_held_prior,
    )
    if expected.body != raw or expected.reference != independently_held_reference:
        raise CheckpointValidationError("checkpoint does not preserve exact state, evidence and prior reference")
    return expected
