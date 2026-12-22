"""Exact reference evidence view, not a closure, approval or storage mechanism."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import re
from typing import ClassVar

from .canonical import AuthorityMode, CanonicalRecord
from .event_provenance import ReconstructionManifest
from .execution import GovernedVersionPin
from .governed_execution import GovernedExecutionContext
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
