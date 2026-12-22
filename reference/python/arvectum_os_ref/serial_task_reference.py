"""In-memory view of one fictional canonical task; no queue writes or authority."""
from dataclasses import dataclass
from enum import Enum
import json
import re

from .canonical import AuthorityMode, CanonicalRecord
from .execution import GovernedVersionPin
from .governed_execution import GovernedExecutionContext
from .identity import Identity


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
