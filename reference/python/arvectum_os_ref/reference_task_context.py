"""Minimal held fictional task context; no retrieval, memory or authority admission."""
from dataclasses import dataclass
from enum import Enum
import re
from typing import ClassVar

from .canonical import CanonicalRecord
from .execution import GovernedVersionPin
from .governed_execution import GovernedExecutionContext, GovernedGateKind
from .identity import Identity
from .security import OrganizationScope
from .serial_task_reference import ReferenceTaskStatus, SerialTaskProjectionError, project_serial_task
from .workflow import OperationSideEffectClass


class ReferenceContextError(ValueError):
    """The proposed context cannot represent the exact held task and sources."""


class ReferenceContextSourceKind(str, Enum):
    CONSTITUTION = "constitution"
    RFC = "rfc"
    ADR = "adr"
    GOVERNANCE = "governance"
    PRODUCT_CONTRACT = "product_contract"
    IMPLEMENTATION = "implementation"
    ROADMAP = "roadmap"
    TASK_MATERIAL = "task_material"
    KNOWLEDGE = "knowledge"
    SKILL = "skill"


@dataclass(frozen=True, slots=True)
class ReferenceContextCitation:
    requirement: str
    kind: ReferenceContextSourceKind
    source: GovernedVersionPin
    clause: str


@dataclass(frozen=True, slots=True)
class HeldReferenceContext:
    """Independently supplied scope/coverage; does not verify source authority."""
    task: CanonicalRecord
    execution: GovernedExecutionContext
    requirements: tuple[str, ...]
    citations: tuple[ReferenceContextCitation, ...]


@dataclass(frozen=True, slots=True)
class ReferenceTaskContext:
    schema_version: ClassVar[int] = 1
    organization: OrganizationScope
    task: GovernedVersionPin
    execution: GovernedVersionPin
    workflow: GovernedVersionPin
    operation: str
    status: ReferenceTaskStatus
    prior_revision: Identity | None
    predecessor: GovernedVersionPin | None
    criteria: tuple[tuple[str, str], ...]
    evidence: tuple[GovernedVersionPin, ...]
    required_gates: tuple[GovernedGateKind, ...]
    gate_decisions: tuple[GovernedVersionPin, ...]
    effects: tuple[OperationSideEffectClass, ...]
    requirements: tuple[str, ...]
    citations: tuple[ReferenceContextCitation, ...]


def project_reference_task_context(
    *, task: CanonicalRecord, execution: GovernedExecutionContext, held: HeldReferenceContext,
    citations: tuple[ReferenceContextCitation, ...], predecessor: CanonicalRecord | None = None,
    evidence: tuple[CanonicalRecord, ...] = (),
) -> ReferenceTaskContext:
    """Project pins and applicable clauses only; never load content or choose a source."""
    if (
        type(task) is not CanonicalRecord or type(execution) is not GovernedExecutionContext
        or type(held) is not HeldReferenceContext or task != held.task or execution != held.execution
        or type(citations) is not tuple or type(held.citations) is not tuple or citations != held.citations
        or not 1 <= len(citations) <= 12 or type(held.requirements) is not tuple
        or not 1 <= len(held.requirements) <= 12
        or not all(type(item) is str and re.fullmatch(r"(?:R|AC)[0-9]{2}", item) for item in held.requirements)
        or len(held.requirements) != len(set(held.requirements))
    ):
        raise ReferenceContextError("exact held task, execution and bounded requirements are required")
    try:
        view = project_serial_task(task, predecessor=predecessor, evidence=evidence, execution=execution)
    except SerialTaskProjectionError as exc:
        raise ReferenceContextError("held task, predecessor or execution is inconsistent") from exc
    if (
        view.status not in (ReferenceTaskStatus.OPEN, ReferenceTaskStatus.IN_PROGRESS, ReferenceTaskStatus.BLOCKED)
        or not 1 <= len(view.criteria) <= 8 or any(len(text.encode("utf8")) > 240 for _, text in view.criteria)
        or len(view.operation_name.encode("utf8")) > 80 or len(view.evidence) > 12
    ):
        raise ReferenceContextError("only one bounded nonterminal task is supported")
    pins = set(execution.material_inputs)
    covered = set()
    keys = set()
    kinds = {}
    for item in citations:
        if (
            type(item) is not ReferenceContextCitation or type(item.kind) is not ReferenceContextSourceKind
            or type(item.requirement) is not str or item.requirement not in held.requirements
            or type(item.source) is not GovernedVersionPin or item.source not in pins
            or item.source.subject_id == view.task.subject_id
            or type(item.clause) is not str or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", item.clause)
        ):
            raise ReferenceContextError("citation must use one exact material source pin and a bounded clause label")
        key = (item.requirement, item.source.version_id, item.clause)
        if key in keys or (item.source.version_id in kinds and kinds[item.source.version_id] is not item.kind):
            raise ReferenceContextError("ambiguous or duplicate clause citation")
        covered.add(item.requirement)
        keys.add(key)
        kinds[item.source.version_id] = item.kind
    if covered != set(held.requirements):
        raise ReferenceContextError("one or more required clauses have no cited source")
    return ReferenceTaskContext(
        execution.organization, view.task, GovernedVersionPin.from_record(execution.record), execution.workflow,
        view.operation_name, view.status, view.prior_revision_id, view.predecessor_task, view.criteria, view.evidence,
        execution.required_gates, tuple(item.version_pin for item in execution.gate_decisions),
        execution.operation_side_effects, held.requirements, citations,
    )
