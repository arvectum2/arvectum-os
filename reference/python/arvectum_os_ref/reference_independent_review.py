"""Independent review reference for SF-063; not authorization or task closure."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .canonical import CanonicalRecord
from .execution import GovernedVersionPin
from .identity import Identity
from .reference_closure_evidence import (
    ReferenceEvidenceGate, ReferenceEvidenceHold, ReferenceEvidenceKind,
    _effective_at, _is_utc, evaluate_reference_evidence_gate, project_reference_closure_evidence,
)
from .serial_task_checkpoint import CheckpointNextAction


class ReferenceReviewState(str, Enum):
    HOLD_EVIDENCE = "HOLD_EVIDENCE"
    HOLD_REVIEW = "HOLD_REVIEW"
    AWAIT_REVIEW = CheckpointNextAction.AWAIT_REVIEW.value
    REVIEW_REJECTED = "REVIEW_REJECTED"
    REVIEW_RECORDED = "REVIEW_RECORDED"


@dataclass(frozen=True, slots=True)
class HeldReferenceReviewAssignment:
    """Externally held fictional assignment; this code does not verify issuer or grant authority."""
    authority: GovernedVersionPin
    role: Identity
    reviewer: Identity
    source: GovernedVersionPin
    execution: GovernedVersionPin
    not_before: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class ReferenceReviewResult:
    state: ReferenceReviewState
    authority: GovernedVersionPin | None = None
    role: Identity | None = None
    decision: GovernedVersionPin | None = None


def _principals(record: CanonicalRecord) -> set[Identity]:
    actor = record.creation_actor
    result = {actor.actual_principal.principal_id}
    if actor.represented_principal is not None:
        result.add(actor.represented_principal.principal_id)
    return result


def inspect_reference_independent_review(
    *, held: ReferenceEvidenceHold, technical_facts: tuple[CanonicalRecord, ...],
    assignment: HeldReferenceReviewAssignment | None,
    submitted: CanonicalRecord | None, independently_held_decision: CanonicalRecord | None,
    evaluated_at: datetime,
) -> ReferenceReviewResult:
    """Record exact fixture attribution separately; REVIEW_RECORDED is never DONE."""
    state = ReferenceReviewState
    if type(held) is not ReferenceEvidenceHold:
        return ReferenceReviewResult(state.HOLD_EVIDENCE)
    gate = evaluate_reference_evidence_gate(
        source_revision=held.source_revision, execution=held.execution, manifest=held.manifest,
        facts=technical_facts, held=held, evaluated_at=evaluated_at,
    )
    if gate is not ReferenceEvidenceGate.EVIDENCE_COMPLETE:
        return ReferenceReviewResult(state.HOLD_EVIDENCE)
    trusted_records = {record.version_id: record for record in held.technical_records}
    if (
        len(technical_facts) != len(trusted_records)
        or {record.version_id: record for record in technical_facts} != trusted_records
    ):
        return ReferenceReviewResult(state.HOLD_EVIDENCE)
    view = project_reference_closure_evidence(
        source_revision=held.source_revision, execution=held.execution, manifest=held.manifest, facts=(),
    )
    author_principals = _principals(held.execution.record)
    for record in technical_facts:
        author_principals.update(_principals(record))
    evidence_pins = (view.source, view.execution, *(GovernedVersionPin.from_record(f) for f in technical_facts))
    used_ids = {value for pin in evidence_pins for value in (pin.version_id, pin.subject_id)}
    if (
        type(assignment) is not HeldReferenceReviewAssignment
        or type(assignment.authority) is not GovernedVersionPin
        or assignment.authority.semantic_type != "example.script-first-independent-review-authority"
        or assignment.authority.authority_scope != "reference-fixture/closure-evidence"
        or assignment.authority.lifecycle_status != "Approved"
        or assignment.authority.version_id.scope != view.organization.organization_id.value
        or assignment.authority.version_id in used_ids or assignment.authority.subject_id in used_ids
        or type(assignment.role) is not Identity or assignment.role.namespace != "governance-role"
        or assignment.role.scope != view.organization.organization_id.value
        or type(assignment.reviewer) is not Identity or assignment.reviewer in author_principals
        or assignment.source != view.source or assignment.execution != view.execution
        or not _is_utc(assignment.not_before) or not _is_utc(assignment.expires_at)
        or not assignment.not_before <= evaluated_at < assignment.expires_at
    ):
        return ReferenceReviewResult(state.HOLD_REVIEW)
    waiting = ReferenceReviewResult(state.AWAIT_REVIEW, assignment.authority, assignment.role)
    if submitted is None:
        return waiting
    if (
        type(submitted) is not CanonicalRecord or submitted.creation_actor.represented_principal is not None
        or submitted.creation_actor.actual_principal.principal_id != assignment.reviewer
        or submitted.subject_id in used_ids or submitted.version_id in used_ids
        or assignment.authority.version_id in (submitted.version_id, submitted.subject_id)
        or assignment.authority.subject_id in (submitted.version_id, submitted.subject_id)
        or not max(assignment.not_before, *(fact.created_at for fact in technical_facts))
               <= submitted.created_at <= evaluated_at
        or not _effective_at(submitted, evaluated_at)
    ):
        return ReferenceReviewResult(state.HOLD_REVIEW)
    if not {assignment.authority.version_id, *(pin.version_id for pin in evidence_pins)}.issubset(submitted.provenance_refs):
        return ReferenceReviewResult(state.HOLD_REVIEW)
    try:
        projected = project_reference_closure_evidence(
            source_revision=held.source_revision, execution=held.execution, manifest=held.manifest, facts=(submitted,),
        )
    except (ValueError, TypeError):
        return ReferenceReviewResult(state.HOLD_REVIEW)
    entry, = projected.entries
    if entry.kind is not ReferenceEvidenceKind.REVIEW:
        return ReferenceReviewResult(state.HOLD_REVIEW)
    if independently_held_decision is None:
        return waiting
    if type(independently_held_decision) is not CanonicalRecord or submitted != independently_held_decision:
        return ReferenceReviewResult(state.HOLD_REVIEW)
    if entry.outcome == "PENDING":
        return waiting
    outcome = state.REVIEW_RECORDED if entry.outcome == "ALLOW" else state.REVIEW_REJECTED
    return ReferenceReviewResult(outcome, assignment.authority, assignment.role, entry.record)
