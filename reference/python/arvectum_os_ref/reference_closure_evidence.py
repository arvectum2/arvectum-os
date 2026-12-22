"""Exact reference evidence view, not a closure, approval or storage mechanism."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import re
from typing import ClassVar

from .canonical import AuthorityMode, CanonicalRecord
from .event_provenance import ReconstructionManifest
from .execution import GovernedVersionPin
from .governed_execution import GovernedExecutionContext, GovernedExecutionLifecycle
from .serial_task_reference import identity_token
from .identity import Identity
from .security import OrganizationScope


class ClosureEvidenceError(ValueError):
    """Reference evidence is malformed or refers to a different exact candidate."""


class ReferenceEvidenceKind(str, Enum):
    ARTIFACT = "artifact"
    TEST = "test"
    REVIEW = "review"


@dataclass(frozen=True, slots=True)
class ReferenceEvidenceEntry:
    record: GovernedVersionPin
    kind: ReferenceEvidenceKind
    name: str
    outcome: str
    recorded_at: datetime
    actor: Identity
    sha256: str | None = None


@dataclass(frozen=True, slots=True)
class ReferenceClosureEvidence:
    schema_version: ClassVar[int] = 1
    source: GovernedVersionPin
    candidate_commit: str
    candidate_tree: str
    execution: GovernedVersionPin
    organization: OrganizationScope
    material_inputs: tuple[GovernedVersionPin, ...]
    entries: tuple[ReferenceEvidenceEntry, ...]


def _payload(record: CanonicalRecord) -> dict[str, str]:
    fields = dict(record.payload)
    if len(fields) != len(record.payload):
        raise ClosureEvidenceError("evidence record has duplicate fields")
    return fields


def _is_reference_record(record, organization, semantic_type):
    return (
        type(record) is CanonicalRecord and record.organization == organization
        and record.authority_mode is AuthorityMode.NATIVE
        and record.authority_scope == "reference-fixture/closure-evidence"
        and record.schema_version == "reference-closure-evidence/1"
        and record.semantic_type == semantic_type
        and record.subject_id.scope == organization.organization_id.value
        and record.version_id.scope == organization.organization_id.value
    )


def project_reference_closure_evidence(
    *,
    source_revision: CanonicalRecord,
    execution: GovernedExecutionContext,
    manifest: ReconstructionManifest,
    facts: tuple[CanonicalRecord, ...],
) -> ReferenceClosureEvidence:
    """Bind known CanonicalRecords to the held reference execution and versions.

    Test results and review outcomes are attributed declarations only. None of
    these values prove an actor's authority, completed checks or canonical closure.
    """
    if type(execution) is not GovernedExecutionContext or type(manifest) is not ReconstructionManifest:
        raise ClosureEvidenceError("exact existing execution context and provenance manifest are required")
    organization = execution.organization
    if not _is_reference_record(source_revision, organization, "example.script-first-source-revision"):
        raise ClosureEvidenceError("reference source revision is outside the evidence scope")
    source = GovernedVersionPin.from_record(source_revision)
    revision = _payload(source_revision)
    if set(revision) != {"commit", "tree"} or not all(re.fullmatch(r"[0-9a-f]{40}", field) for field in revision.values()):
        raise ClosureEvidenceError("source revision must name an exact commit and tree")
    execution_pin = GovernedVersionPin.from_record(execution.record)
    if (
        source not in execution.material_inputs or manifest.organization != organization
        or manifest.execution_subject_id != execution.execution_subject_id
        or execution_pin not in manifest.execution_versions or manifest.workflow != execution.workflow
        or manifest.operation_name != execution.operation_name or manifest.material_inputs != execution.material_inputs
        or manifest.product_contract != execution.product_contract
        or manifest.gate_decisions != tuple(gate.version_pin for gate in execution.gate_decisions)
    ):
        raise ClosureEvidenceError("manifest, revision and held execution versions do not match")
    if type(facts) is not tuple:
        raise ClosureEvidenceError("evidence facts must be an immutable tuple")

    seen_versions = set()
    seen_names = set()
    entries = []
    for fact in facts:
        if not _is_reference_record(fact, organization, "example.script-first-evidence-fact"):
            raise ClosureEvidenceError("evidence fact is outside the reference scope")
        fields = _payload(fact)
        try:
            kind = ReferenceEvidenceKind(fields.get("kind"))
        except ValueError as exc:
            raise ClosureEvidenceError("unknown reference evidence role") from exc
        name = fields.get("name", "")
        expected = {"kind", "name", "source_version", "execution_version"}
        if kind is ReferenceEvidenceKind.ARTIFACT:
            expected.add("sha256")
        allowed_states = {
            ReferenceEvidenceKind.ARTIFACT: {"RECORDED"},
            ReferenceEvidenceKind.TEST: {"PASS", "FAIL", "UNKNOWN"},
            ReferenceEvidenceKind.REVIEW: {"ALLOW", "DENY", "PENDING"},
        }[kind]
        if (
            set(fields) != expected or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", name)
            or fact.version_id in seen_versions or (kind, name) in seen_names
            or fact.lifecycle_status not in allowed_states
            or fields["source_version"] != identity_token(source.version_id)
            or fields["execution_version"] != identity_token(execution_pin.version_id)
            or not {source.version_id, execution_pin.version_id}.issubset(fact.provenance_refs)
        ):
            raise ClosureEvidenceError("evidence fact has wrong revision, execution, role or outcome")
        pin = GovernedVersionPin.from_record(fact)
        digest = fields.get("sha256")
        if kind is ReferenceEvidenceKind.ARTIFACT and (
            not re.fullmatch(r"[0-9a-f]{64}", digest) or pin not in manifest.results
        ):
            raise ClosureEvidenceError("artifact must bind a content digest to an exact manifested result")
        seen_versions.add(fact.version_id)
        seen_names.add((kind, name))
        entries.append(ReferenceEvidenceEntry(
            record=pin, kind=kind, name=name, outcome=fact.lifecycle_status,
            recorded_at=fact.created_at, actor=fact.creation_actor.actual_principal.principal_id,
            sha256=digest,
        ))
    return ReferenceClosureEvidence(
        source, revision["commit"], revision["tree"], execution_pin,
        organization, execution.material_inputs, tuple(entries),
    )


@dataclass(frozen=True, slots=True)
class ReferenceEvidenceHold:
    """Independently supplied fictional candidate, technical requirements and window.

    The caller is responsible for the provenance of this hold. Its fields are
    not a source lookup, digest measurement, independent review or permission.
    """
    source_revision: CanonicalRecord
    execution: GovernedExecutionContext
    manifest: ReconstructionManifest
    required_artifacts: tuple[tuple[str, str], ...]
    required_tests: tuple[str, ...]
    technical_records: tuple[CanonicalRecord, ...]
    not_before: datetime
    expires_at: datetime


class ReferenceEvidenceGate(str, Enum):
    EVIDENCE_COMPLETE = "EVIDENCE_COMPLETE"
    HOLD_INVALID = "HOLD_INVALID"
    HOLD_CANDIDATE = "HOLD_CANDIDATE"
    HOLD_MISSING = "HOLD_MISSING"
    HOLD_STALE = "HOLD_STALE"
    HOLD_FAILED = "HOLD_FAILED"
    HOLD_UNVERIFIED = "HOLD_UNVERIFIED"


def _is_utc(value) -> bool:
    return type(value) is datetime and value.utcoffset() == timedelta(0)


def _is_evidence_name(value) -> bool:
    return type(value) is str and re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", value) is not None


def _effective_at(record: CanonicalRecord, at: datetime) -> bool:
    return (record.effective_from is None or record.effective_from <= at) and (
        record.effective_until is None or at < record.effective_until
    )


def evaluate_reference_evidence_gate(
    *, source_revision: CanonicalRecord, execution: GovernedExecutionContext,
    manifest: ReconstructionManifest, facts: tuple[CanonicalRecord, ...],
    held: ReferenceEvidenceHold, evaluated_at: datetime,
) -> ReferenceEvidenceGate:
    """Check technical evidence for this exact held fiction, without closing work."""
    gate = ReferenceEvidenceGate
    if (
        type(held) is not ReferenceEvidenceHold
        or not all(_is_utc(t) for t in (held.not_before, held.expires_at, evaluated_at))
        or held.not_before >= held.expires_at
        or type(held.required_artifacts) is not tuple or not held.required_artifacts
        or type(held.required_tests) is not tuple or not held.required_tests
        or not all(
            type(item) is tuple and len(item) == 2 and _is_evidence_name(item[0])
            and type(item[1]) is str and re.fullmatch(r"[0-9a-f]{64}", item[1])
            for item in held.required_artifacts
        )
        or type(held.technical_records) is not tuple
        or len(held.technical_records) != len(held.required_artifacts) + len(held.required_tests)
        or not all(type(record) is CanonicalRecord for record in held.technical_records)
        or len({record.version_id for record in held.technical_records}) != len(held.technical_records)
        or not all(_is_evidence_name(name) for name in held.required_tests)
        or len(dict(held.required_artifacts)) != len(held.required_artifacts)
        or len(set(held.required_tests)) != len(held.required_tests)
    ):
        return gate.HOLD_INVALID
    if not held.not_before <= evaluated_at < held.expires_at:
        return gate.HOLD_STALE
    if (
        type(source_revision) is not CanonicalRecord or type(execution) is not GovernedExecutionContext
        or type(manifest) is not ReconstructionManifest
        or source_revision != held.source_revision or execution != held.execution or manifest != held.manifest
        or execution.lifecycle is not GovernedExecutionLifecycle.SUCCEEDED or not execution.gates_satisfied
    ):
        return gate.HOLD_CANDIDATE
    if (
        not source_revision.created_at <= execution.record.created_at <= evaluated_at
        or not _effective_at(source_revision, evaluated_at) or not _effective_at(execution.record, evaluated_at)
    ):
        return gate.HOLD_STALE
    try:
        view = project_reference_closure_evidence(
            source_revision=source_revision, execution=execution, manifest=manifest, facts=facts,
        )
    except (ValueError, TypeError):
        return gate.HOLD_INVALID
    artifacts = {}
    tests = {}
    review_denied = False
    technical_records = {}
    for entry, record in zip(view.entries, facts):
        if (
            not max(held.not_before, execution.record.created_at) <= entry.recorded_at <= evaluated_at
            or not _effective_at(record, evaluated_at)
        ):
            return gate.HOLD_STALE
        if entry.kind is not ReferenceEvidenceKind.REVIEW:
            technical_records[record.version_id] = record
        if entry.kind is ReferenceEvidenceKind.ARTIFACT:
            artifacts[entry.name] = entry.sha256
        elif entry.kind is ReferenceEvidenceKind.TEST:
            tests[entry.name] = entry.outcome
        elif entry.outcome == "DENY":
            review_denied = True
    if review_denied or "FAIL" in tests.values():
        return gate.HOLD_FAILED
    required_artifacts = dict(held.required_artifacts)
    if not required_artifacts.keys() <= artifacts.keys() or not set(held.required_tests) <= tests.keys():
        return gate.HOLD_MISSING
    if technical_records != {record.version_id: record for record in held.technical_records} or any(
        artifacts[name] != digest for name, digest in required_artifacts.items()
    ) or any(
        status != "PASS" for status in tests.values()
    ):
        return gate.HOLD_UNVERIFIED
    # A pending, absent or positive review never creates a permission here.
    return gate.EVIDENCE_COMPLETE
