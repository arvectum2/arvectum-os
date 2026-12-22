"""SF-101: versioned OS reference projection, not a Workspace route or write surface."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import json

from .canonical import CanonicalRecord
from .executor_policy_reference import ExecutorFixtureScope, ExecutorPolicyProjection, ExecutorPolicySource
from .execution import GovernedVersionPin
from .governed_execution import GovernedExecutionContext
from .serial_task_checkpoint import CheckpointReference, CheckpointValidationError, verify_reference_checkpoint
from .serial_task_reference import SerialTaskProjectionError, project_serial_task


TASK_VIEW_SCHEMA = "arvectum.workspace.script-first-reference-task/1"


class ReferenceWorkspaceTaskError(ValueError):
    """The exact held source cannot support the synthetic read model."""


@dataclass(frozen=True, slots=True)
class HeldWorkspaceTaskSource:
    task: CanonicalRecord
    policy: ExecutorPolicyProjection
    checkpoint: CheckpointReference
    claim_sha256: str
    as_of: datetime
    execution: GovernedExecutionContext | None = None
    predecessor: CanonicalRecord | None = None
    evidence: tuple[CanonicalRecord, ...] = ()
    prior_checkpoint: CheckpointReference | None = None


def _pin(pin: GovernedVersionPin) -> dict:
    def identity(value):
        return (value.namespace, value.value, value.scope)
    return {"subject": identity(pin.subject_id), "version": identity(pin.version_id)}


def project_workspace_reference_task(
    *, task: CanonicalRecord, policy: ExecutorPolicyProjection, raw_checkpoint: bytes, claim_marker: bytes,
    held: HeldWorkspaceTaskSource, execution: GovernedExecutionContext | None = None,
    predecessor: CanonicalRecord | None = None, evidence: tuple[CanonicalRecord, ...] = (),
) -> bytes:
    """Return a narrowly allowlisted point-in-time fixture payload, never route it."""
    if (
        type(held) is not HeldWorkspaceTaskSource or type(task) is not CanonicalRecord
        or task != held.task or type(policy) is not ExecutorPolicyProjection or policy != held.policy
        or type(policy.scope) is not ExecutorFixtureScope or type(policy.source) is not ExecutorPolicySource
        or policy.scope.organization != task.organization or policy.scope.environment != "reference-python-local-fixture"
        or policy.fail_closed_mode != "REVIEW" or policy.exception_refs != ()
        or type(held.as_of) is not datetime or held.as_of.utcoffset() != timedelta(0) or held.as_of < task.created_at
        or execution != held.execution or predecessor != held.predecessor
        or type(evidence) is not tuple or len(evidence) > 12 or evidence != held.evidence
        or any(type(fact) is not CanonicalRecord or fact.created_at > held.as_of for fact in evidence)
        or (execution is not None and (type(execution) is not GovernedExecutionContext
                                      or execution.record.created_at > held.as_of))
        or (predecessor is not None and (type(predecessor) is not CanonicalRecord
                                        or predecessor.created_at > held.as_of))
    ):
        raise ReferenceWorkspaceTaskError("projection requires the exact held fixture inputs")
    try:
        view = project_serial_task(task, predecessor=predecessor, evidence=evidence, execution=execution)
        if policy.scope.operation_name != view.operation_name:
            raise ReferenceWorkspaceTaskError("fixture policy scope does not match the task operation")
        packet = verify_reference_checkpoint(
            raw_checkpoint, independently_held_reference=held.checkpoint, view=view,
            claim_marker=claim_marker, independently_held_claim_sha=held.claim_sha256,
            independently_held_prior=held.prior_checkpoint,
        )
    except (SerialTaskProjectionError, CheckpointValidationError) as exc:
        raise ReferenceWorkspaceTaskError("fixture task or independently held checkpoint did not verify") from exc
    shape = json.loads(packet.body)
    projected = {
        "schema": TASK_VIEW_SCHEMA,
        "derived": True,
        "canonical_authority": False,
        "organizational_authority_provided": False,
        "execution_authorized": False,
        "source_state": "held_fixture_snapshot",
        "source_as_of": held.as_of.isoformat(),
        "task": {**_pin(view.task), "status": view.status.value},
        "execution": _pin(view.execution) if view.execution else None,
        "checkpoint": {"generation": packet.reference.generation, "sha256": packet.reference.sha256,
                       "next_action": shape["next_action"]},
        "policy": {"revision": policy.source.revision, "sha256": policy.source.sha256},
        "evidence": tuple(_pin(item) for item in view.evidence),
    }
    body = json.dumps(projected, separators=(",", ":"), sort_keys=True, ensure_ascii=True).encode("ascii")
    if len(body) > 16_384:
        raise ReferenceWorkspaceTaskError("bounded fixture projection is too large")
    return body
