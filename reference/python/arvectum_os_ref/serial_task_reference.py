"""In-memory view of one fictional canonical task; no queue writes or authority."""
from dataclasses import dataclass
from enum import Enum
from datetime import datetime
import json
import re

from .canonical import AuthorityMode, CanonicalRecord
from .canonical_lineage import CanonicalLineage, CanonicalLineageConflictError
from .execution import GovernedVersionPin
from .governed_execution import (
    GovernedExecutionContext, GovernedExecutionLifecycle, GovernedExecutionLineage,
    GovernedGateKind, evaluate_required_gates,
)
from .identity import Identity
from .workflow import OperationSideEffectClass


REFERENCE_TASK_SEMANTIC = "example.script-first-serial-task"
REFERENCE_TASK_SCHEMA = "reference-serial-task/1"
REFERENCE_TASK_SCOPE = "reference-fixture/serial-task"


class SerialTaskProjectionError(ValueError):
    """The supplied reference task does not preserve its canonical evidence."""


class ReferenceTaskStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    PASS = "PASS"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True, slots=True)
class SerialTaskView:
    task: GovernedVersionPin
    prior_revision_id: Identity | None
    predecessor_task: GovernedVersionPin | None
    operation_name: str
    criteria: tuple[tuple[str, str], ...]
    status: ReferenceTaskStatus
    evidence: tuple[GovernedVersionPin, ...]
    execution: GovernedVersionPin | None


def identity_token(identity: Identity) -> str:
    """Lossless textual reference for the existing CanonicalRecord string payload."""
    return json.dumps((identity.namespace, identity.value, identity.scope), separators=(",", ":"))


def _is_reference_task(record: CanonicalRecord) -> bool:
    return (
        type(record) is CanonicalRecord and record.authority_mode is AuthorityMode.NATIVE
        and record.semantic_type == REFERENCE_TASK_SEMANTIC
        and record.schema_version == REFERENCE_TASK_SCHEMA
        and record.authority_scope == REFERENCE_TASK_SCOPE
        and record.subject_id.scope == record.organization.organization_id.value
        and record.version_id.scope == record.organization.organization_id.value
    )


def project_serial_task(
    record: CanonicalRecord,
    *,
    predecessor: CanonicalRecord | None = None,
    evidence: tuple[CanonicalRecord, ...] = (),
    execution: GovernedExecutionContext | None = None,
) -> SerialTaskView:
    """Project only exact supplied references; do not admit a task or close a gate."""
    if not _is_reference_task(record):
        raise SerialTaskProjectionError("only the scoped reference task schema is supported")
    task = GovernedVersionPin.from_record(record)
    try:
        status = ReferenceTaskStatus(record.lifecycle_status)
    except ValueError as exc:
        raise SerialTaskProjectionError("canonical task status is unknown") from exc
    payload = dict(record.payload)
    if len(payload) != len(record.payload):
        raise SerialTaskProjectionError("canonical task payload keys must be unique")
    operation = payload.pop("operation", "")
    if not operation.strip() or not operation.isprintable():
        raise SerialTaskProjectionError("declared task operation is required")
    predecessor_payload = (payload.pop("predecessor.subject", None), payload.pop("predecessor.version", None))
    predecessor_pin = None
    if predecessor is not None:
        if (
            not _is_reference_task(predecessor) or predecessor.organization != record.organization
            or predecessor.subject_id == task.subject_id
            or predecessor_payload != (identity_token(predecessor.subject_id), identity_token(predecessor.version_id))
            or not {predecessor.subject_id, predecessor.version_id}.issubset(record.provenance_refs)
        ):
            raise SerialTaskProjectionError("task dependency must be an exact separate predecessor record")
        predecessor_pin = GovernedVersionPin.from_record(predecessor)
    elif predecessor_payload != (None, None):
        raise SerialTaskProjectionError("declared predecessor evidence is missing")

    if type(evidence) is not tuple or any(
        type(item) is not CanonicalRecord or item.organization != record.organization
        or item.subject_id == task.subject_id
        or not {item.subject_id, item.version_id}.issubset(record.provenance_refs)
        for item in evidence
    ) or len({item.version_id for item in evidence}) != len(evidence):
        raise SerialTaskProjectionError("task evidence must be unique exact same-organization references")
    for index, item in enumerate(evidence, 1):
        if payload.pop(f"evidence.{index}", None) != identity_token(item.version_id):
            raise SerialTaskProjectionError("task evidence Version must match the canonical payload")

    criteria = tuple(sorted(
        (key[10:], value) for key, value in payload.items()
        if re.fullmatch(r"criterion\.[A-Za-z0-9_-]{1,32}", key) and value.strip() and value.isprintable()
    ))
    if not criteria or len(criteria) != len(payload):
        raise SerialTaskProjectionError("task criteria must be explicit and no unknown payload is allowed")

    execution_pin = None
    if execution is not None:
        if (
            type(execution) is not GovernedExecutionContext or execution.organization != record.organization
            or execution.operation_name != operation or task not in execution.material_inputs
        ):
            raise SerialTaskProjectionError("reference execution must pin this exact task Version and operation")
        execution_pin = GovernedVersionPin.from_record(execution.record)
    return SerialTaskView(
        task, record.predecessor_version_id, predecessor_pin, operation, criteria, status,
        tuple(GovernedVersionPin.from_record(item) for item in evidence), execution_pin,
    )

# Reference equivalents of executor-policy v2 ready/in_progress/blocked/done.
_ALLOWED_TRANSITIONS = frozenset({
    (ReferenceTaskStatus.OPEN, ReferenceTaskStatus.IN_PROGRESS),
    (ReferenceTaskStatus.IN_PROGRESS, ReferenceTaskStatus.BLOCKED),
    (ReferenceTaskStatus.BLOCKED, ReferenceTaskStatus.IN_PROGRESS),
    (ReferenceTaskStatus.IN_PROGRESS, ReferenceTaskStatus.PASS),
})


def validate_serial_task_successor(
    *,
    prior_lineage: CanonicalLineage,
    independently_held_head: GovernedVersionPin,
    proposed: CanonicalRecord,
    predecessor: CanonicalRecord | None = None,
    prior_evidence: tuple[CanonicalRecord, ...] = (),
    proposed_evidence: tuple[CanonicalRecord, ...] = (),
    independently_held_evidence: tuple[CanonicalRecord, ...] = (),
    completed_execution: GovernedExecutionLineage | None = None,
) -> CanonicalLineage:
    """Validate one candidate append to the already reviewed lineage, without writing it.

    Inputs must be separately verified reference evidence. A returned lineage
    is not persistence, self-approval, or permission to mutate a real task.
    """
    if type(prior_lineage) is not CanonicalLineage or type(independently_held_head) is not GovernedVersionPin:
        raise SerialTaskProjectionError("an independently held task head is required")
    head = prior_lineage.head
    before = project_serial_task(head, predecessor=predecessor, evidence=prior_evidence)
    after = project_serial_task(proposed, predecessor=predecessor, evidence=proposed_evidence)
    if (
        before.task != independently_held_head or proposed.predecessor_version_id != head.version_id
        or proposed.created_at < head.created_at or proposed.accountable_owner_id != head.accountable_owner_id
        or before.operation_name != after.operation_name or before.criteria != after.criteria
        or before.predecessor_task != after.predecessor_task
    ):
        raise SerialTaskProjectionError("stale head or changed task declaration")
    if (before.status, after.status) not in _ALLOWED_TRANSITIONS:
        raise SerialTaskProjectionError("reference task transition is not allowed")

    if after.status is ReferenceTaskStatus.PASS:
        if type(independently_held_evidence) is not tuple or proposed_evidence != independently_held_evidence:
            raise SerialTaskProjectionError("PASS evidence must match the independently held records")
        _require_reference_completion(head, proposed, before, proposed_evidence, completed_execution)
    elif prior_evidence != proposed_evidence or independently_held_evidence or completed_execution is not None:
        raise SerialTaskProjectionError("this transition cannot add completion evidence")

    try:
        return CanonicalLineage(prior_lineage.records + (proposed,))
    except CanonicalLineageConflictError as exc:
        raise SerialTaskProjectionError("reference task lineage is contradictory") from exc


def _require_reference_completion(
    head: CanonicalRecord, proposed: CanonicalRecord, before: SerialTaskView,
    evidence: tuple[CanonicalRecord, ...], lineage: GovernedExecutionLineage | None,
) -> None:
    execution = _verified_reference_success(lineage, head.created_at)
    if (
        execution is None
        or execution.lifecycle is not GovernedExecutionLifecycle.SUCCEEDED
        or execution.organization != head.organization
        or execution.operation_name != before.operation_name
        or execution.operation_side_effects != (OperationSideEffectClass.READ_ONLY,)
        or before.task not in execution.material_inputs
        or not {GovernedGateKind.AUTHORIZATION, GovernedGateKind.DATA_GOVERNANCE}.issubset(execution.required_gates)
        or not execution.gates_satisfied
        or not head.created_at <= execution.record.created_at <= proposed.created_at
        or not {execution.record.subject_id, execution.record.version_id}.issubset(proposed.provenance_refs)
    ):
        raise SerialTaskProjectionError("PASS requires exact successful gated reference execution")
    done = set()
    needs = {criterion for criterion, _ in before.criteria}
    for record in evidence:
        fields = dict(record.payload)
        criterion = fields.get("criterion")
        expected = {
            "criterion": criterion,
            "outcome": "PASS",
            "task.subject": identity_token(head.subject_id),
            "task.version": identity_token(head.version_id),
            "execution.version": identity_token(execution.record.version_id),
        }
        if (
            record.semantic_type != "example.script-first-criterion-result"
            or record.authority_mode is not AuthorityMode.NATIVE
            or record.authority_scope != REFERENCE_TASK_SCOPE
            or record.lifecycle_status != "PASS"
            or not execution.record.created_at <= record.created_at <= proposed.created_at
            or len(record.payload) != len(expected) or fields != expected
            or criterion not in needs or criterion in done
            or not {head.subject_id, head.version_id, execution.record.version_id}.issubset(record.provenance_refs)
        ):
            raise SerialTaskProjectionError("criterion result is missing, mismatched or not confirmed")
        done.add(criterion)
    if done != needs:
        raise SerialTaskProjectionError("PASS requires exact evidence for every criterion")

def _verified_reference_success(
    lineage: GovernedExecutionLineage | None, earliest: datetime,
) -> GovernedExecutionContext | None:
    if type(lineage) is not GovernedExecutionLineage:
        return None
    final = lineage.head()
    if final.lifecycle is not GovernedExecutionLifecycle.SUCCEEDED:
        return None
    try:
        running = lineage.exact(final.record.predecessor_version_id)
        ready = lineage.exact(running.record.predecessor_version_id)
        waiting = lineage.exact(ready.record.predecessor_version_id)
        if (
            (waiting.lifecycle, ready.lifecycle, running.lifecycle, final.lifecycle) != (
                GovernedExecutionLifecycle.AWAITING_GATE, GovernedExecutionLifecycle.READY,
                GovernedExecutionLifecycle.RUNNING, GovernedExecutionLifecycle.SUCCEEDED,
            )
            or not earliest <= waiting.record.created_at <= ready.record.created_at <= running.record.created_at <= final.record.created_at
            or ready.gate_decisions != final.gate_decisions or running.gate_decisions != final.gate_decisions
            or any(
                row.material_inputs != final.material_inputs or row.workflow != final.workflow
                or row.operation_name != final.operation_name or row.product_contract != final.product_contract
                or row.required_gates != final.required_gates or row.operation_side_effects != final.operation_side_effects
                for row in (waiting, ready, running)
            )
            or any(
                not waiting.record.created_at <= item.record.created_at <= ready.record.created_at
                or (item.record.effective_from is not None and item.record.effective_from > ready.record.created_at)
                or (item.record.effective_until is not None and item.record.effective_until <= final.record.created_at)
                for item in final.gate_decisions
            )
        ):
            return None
        if not evaluate_required_gates(execution=waiting, decisions=final.gate_decisions).can_proceed:
            return None
    except (KeyError, ValueError):
        return None
    return final
