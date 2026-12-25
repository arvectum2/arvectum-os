"""Owner-local authorization binding for the AWM paired-release transaction.

No new grant, credential, approved decision, execution or provider registration
is issued here. The native host must supply the current trusted decision/
execution source and the fixed, already-authorized service lifecycle binding.
This extension never loads either from request data, executes shell strings,
edits native policy, or falls back to the observation endpoint.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Protocol

import p7_04_persistent_access as p704
from arvectum_os_ref.canonical import AuthorityMode, CanonicalRecord
from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.governed_execution import (
    GovernedExecutionContext, GovernedGateKind, require_consequential_operation_admission,
)
from arvectum_os_ref.homepage_release_handoff import prepare_handoff
from arvectum_os_ref.identity import Identity
from arvectum_os_ref.workflow import OperationSideEffectClass
from workspace_app.access import AccessContext


OPERATION = "awm.homepage.release"
RESOURCE = "awm-homepage-paired-release"
ACTIONS = frozenset(("prepare", "switch", "rollback"))
REQUIRED_GATES = frozenset(GovernedGateKind)
SCOPE = "awm.homepage.paired-release"


class ReleaseUnavailable(PermissionError):
    """The current exact authorized native operation cannot be established."""


@dataclass(frozen=True)
class ApprovalBinding:
    """Resolved by the trusted existing authority source, not by the request.

    The source must resolve its current, non-revoked exact decision version,
    independently verify owner authority and the exact review/contract/workflow
    versions. These fields are consistency checks, not an approval issuer.
    """
    release_material: CanonicalRecord
    decision_version: Identity
    organizational_authority_basis: Identity
    product_contract: GovernedVersionPin
    workflow: GovernedVersionPin
    owner: Identity
    organization: Identity
    authorization_grant_id: str
    expires_at: datetime
    actions: frozenset[str]


@dataclass(frozen=True)
class ExecutionBinding:
    """Current, resolved canonical execution and exact material command."""
    execution: GovernedExecutionContext
    command_material: CanonicalRecord
    authorization_basis: Identity
    authorization_grant_id: str


class AuthoritySource(Protocol):
    """Trusted native source; no construction from incoming claims."""
    def current_approval(self, decision_ref: str) -> ApprovalBinding: ...
    def current_execution(self, operation_id: str) -> ExecutionBinding: ...


class NativeReleaseService(Protocol):
    """Fixed native lifecycle service registered by the real host, not a loader.

    Mutating methods must revalidate current P7.04 grant, non-revoked/unexpired
    exact owner decision and current admitted execution atomically at their
    effect boundary, enforce an operation-ID fence and existing service
    lifecycle permissions, and persist authentic terminal results. Readbacks
    must be authenticated and scoped. No observation-only admission is valid.
    reconcile_pre_effect is the explicit owner-local native reconciliation
    of an operation whose dispatch may never have entered the service (e.g.
    process crash or authority rejection). It may return a terminal no-effect
    result only if the service verifies the authentic exact AWM PENDING
    journal claim and owner-local reconciliation request, proves zero effects
    and durably fences late dispatch of that exact ID. It must not fence
    merely computable future operation IDs. If it cannot prove this, it returns UNKNOWN
    or IN_PROGRESS, never an inferred denial. It cannot dispatch an effect.
    The three effect methods are distinct; there is no arbitrary command API.
    """
    def prepare(self, request, execution: GovernedExecutionContext) -> None: ...
    def switch(self, request, execution: GovernedExecutionContext) -> None: ...
    def rollback(self, request, execution: GovernedExecutionContext) -> None: ...
    def observe(self, release): ...
    def operation_result(self, request): ...
    def reconcile_pre_effect(self, request): ...
    def verify_first_cycle(self, request, after: str): ...


def _id_payload(value: Identity) -> dict[str, str]:
    return {"namespace": value.namespace, "value": value.value, "scope": value.scope}


def canonical_decision_ref(value: Identity) -> str:
    """Exact full OS Version Identity; value-only aliases are not accepted."""
    _require(isinstance(value, Identity), "decision must use full OS Identity")
    return json.dumps(_id_payload(value), sort_keys=True, separators=(",", ":"))


def _canonical_ref_in_scope(ref: str, scope: str) -> Identity:
    _require(type(ref) is str and 0 < len(ref) <= 512, "bounded full decision reference required")
    try:
        value = json.loads(ref)
        if type(value) is not dict or set(value) != {"namespace", "value", "scope"}:
            raise ValueError("decision identity shape")
        identity = Identity(value["namespace"], value["value"], value["scope"])
    except (TypeError, ValueError) as exc:
        raise ReleaseUnavailable("malformed full decision identity") from exc
    _require(canonical_decision_ref(identity) == ref and identity.scope == scope,
             "noncanonical or out-of-scope decision reference")
    return identity


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ReleaseUnavailable(message)


def _time(value: datetime) -> datetime:
    _require(isinstance(value, datetime) and value.tzinfo is not None and
             value.utcoffset() is not None, "decision expiry needs an aware timestamp")
    return value.astimezone(timezone.utc)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class P704ReleaseAccess:
    """Reuse the stock P7.04 authorization API; never provision a grant.

    The AccessContext and credential-file reference are held by the trusted
    owner-local host. They are not accepted through an AWM release request.
    P7.04 re-authenticates and checks its exact existing operation/resource
    grant on every use. The Workspace grant is not the release grant.
    """

    def __init__(self, runtime_root: Path, access: AccessContext, credential_file: Path):
        self.runtime_root = Path(runtime_root)
        self.access = access
        self.credential_file = Path(credential_file)

    def authorize(self) -> p704.AccessDecision:
        a = self.access
        _require(isinstance(a, AccessContext) and a.principal_kind == "human",
                 "owner-local human access required")
        state = p704.load_access_store(self.runtime_root)
        humans = [p for p in state["principals"].values()
                  if p["kind"] == "human" and p["status"] == "enabled"]
        _require(len(humans) == 1 and humans[0]["identity"] == _id_payload(a.actor) and
                 state["organization"] == _id_payload(a.organization),
                 "owner-operated scope changed")
        decision = p704.authorize_from_credential_file(
            self.runtime_root, organization=a.organization, principal=a.actor,
            credential_id=a.credential_id, credential_file=self.credential_file,
            operation=OPERATION, resource=RESOURCE, access_path="local",
        )
        _require(decision.allowed is True and decision.principal_kind == "human" and
                 bool(decision.grant_id) and decision.operation == OPERATION and
                 decision.resource == RESOURCE and decision.access_path == "local" and
                 decision.organization == _id_payload(a.organization) and
                 decision.principal == _id_payload(a.actor) and
                 decision.credential_id == a.credential_id and
                 decision.operational_access_only is True and
                 decision.organizational_authority_satisfied is False and
                 decision.consequential_approval_satisfied is False,
                 "exact P7.04 release access unavailable")
        return decision


class NativeReleaseProvider:
    """Structural implementation of AWM ReleaseProvider's fixed entry points.

    Registered in trusted host code against a previously prepared exact
    review. AWM's public typed request/readback contract remains product-owned;
    this binding does not import its private implementation or duplicate it.
    """

    def __init__(self, *, review: dict, access: P704ReleaseAccess,
                 authority: AuthoritySource, service: NativeReleaseService,
                 clock=lambda: datetime.now(timezone.utc)):
        handoff = prepare_handoff(review)
        self.review_sha256 = handoff["review_sha256"]
        self.previous = tuple(handoff["previous"][name] for name in ("renderer_sha256", "reader_sha256"))
        self.candidate = tuple(handoff["candidate"][name] for name in ("renderer_sha256", "reader_sha256"))
        self.access = access
        self.authority = authority
        self.service = service
        self.clock = clock

    @staticmethod
    def _pair(pair) -> tuple[str, str]:
        return pair.renderer_sha256, pair.reader_sha256

    def _check_release(self, release) -> None:
        _require(release.review_sha256 == self.review_sha256 and
                 self._pair(release.previous) == self.previous and
                 self._pair(release.candidate) == self.candidate,
                 "request is not the registered exact release pair")

    def _check_request(self, request) -> str:
        self._check_release(request.release)
        action = getattr(request.action, "value", None)
        _require(type(action) is str and action in ACTIONS, "unsupported release action")
        _canonical_ref_in_scope(request.decision_ref, self.access.access.organization.value)
        expected = _digest(json.dumps(["awm.homepage.release-operation/1", self.review_sha256,
                                       _digest(request.decision_ref), action], separators=(",", ":")))
        _require(request.operation_id == expected, "operation ID does not match release/decision/action")
        return action

    def _check_material(self, material: CanonicalRecord, semantic: str, payload: dict[str, str]):
        _require(isinstance(material, CanonicalRecord) and material.semantic_type == semantic and
                 material.authority_mode is AuthorityMode.NATIVE and
                 material.authority_scope == SCOPE and
                 material.organization.organization_id == self.access.access.organization and
                 len(material.payload) == len(payload) and dict(material.payload) == payload,
                 "resolved canonical material does not match exact product scope")

    def _approval(self, release, decision_ref: str, technical: p704.AccessDecision) -> ApprovalBinding:
        self._check_release(release)
        _canonical_ref_in_scope(decision_ref, self.access.access.organization.value)
        a = self.authority.current_approval(decision_ref)
        actor = self.access.access
        _require(isinstance(a, ApprovalBinding) and a.owner == actor.actor and
                 a.organization == actor.organization and
                 canonical_decision_ref(a.decision_version) == decision_ref and
                 a.decision_version.scope == actor.organization.value and
                 a.organizational_authority_basis.scope == actor.organization.value and
                 a.organizational_authority_basis != a.decision_version and
                 a.authorization_grant_id == technical.grant_id and a.actions == ACTIONS and
                 _time(self.clock()) < _time(a.expires_at),
                 "current exact owner decision unavailable")
        _require(a.product_contract.semantic_type == "platform.product-contract" and
                 a.product_contract.lifecycle_status in ("Provisional", "Stable") and
                 a.workflow.semantic_type == "platform.workflow" and
                 a.workflow.lifecycle_status == "Approved" and
                 a.product_contract.version_id.scope == actor.organization.value and
                 a.workflow.version_id.scope == actor.organization.value,
                 "approved product/workflow contract version unavailable")
        self._check_material(a.release_material, "awm.homepage.release-review", {
            "review_sha256": self.review_sha256,
            "previous_renderer_sha256": self.previous[0], "previous_reader_sha256": self.previous[1],
            "candidate_renderer_sha256": self.candidate[0], "candidate_reader_sha256": self.candidate[1],
        })
        return a

    def validate_decision(self, release, decision_ref: str) -> None:
        self._approval(release, decision_ref, self.access.authorize())

    def dispatch(self, request) -> None:
        action = self._check_request(request)
        technical = self.access.authorize()
        approval = self._approval(request.release, request.decision_ref, technical)
        b = self.authority.current_execution(request.operation_id)
        _require(isinstance(b, ExecutionBinding) and
                 b.authorization_grant_id == technical.grant_id,
                 "execution does not bind the current release grant")
        x = b.execution
        self._check_material(b.command_material, "awm.homepage.release-operation", {
            "review_sha256": self.review_sha256, "operation_id": request.operation_id,
            "action": action, "decision_ref": request.decision_ref,
        })
        _require(isinstance(x, GovernedExecutionContext) and
                 x.organization.organization_id == approval.organization and
                 x.initiating_actor.actual_principal.principal_id == approval.owner and
                 x.workflow == approval.workflow and x.product_contract == approval.product_contract and
                 x.operation_name == OPERATION + "." + action and
                 x.operation_side_effects == (OperationSideEffectClass.EXTERNAL_MUTATION,) and
                 frozenset(x.required_gates) == REQUIRED_GATES and
                 set(x.material_inputs) == {GovernedVersionPin.from_record(approval.release_material),
                                            GovernedVersionPin.from_record(b.command_material)},
                 "execution not the exact reviewed release operation")
        gates = {g.kind: g for g in x.gate_decisions}
        _require(set(gates) == REQUIRED_GATES and
                 gates[GovernedGateKind.AUTHORIZATION].basis_ref == b.authorization_basis and
                 gates[GovernedGateKind.ORGANIZATIONAL_AUTHORITY].basis_ref ==
                 approval.organizational_authority_basis and
                 gates[GovernedGateKind.CONSEQUENTIAL_APPROVAL].basis_ref == approval.decision_version,
                 "execution lacks exact independent authorization/authority/approval evidence")
        _require(len({b.authorization_basis, approval.organizational_authority_basis,
                      approval.decision_version}) == 3, "authority bases must remain distinct")
        require_consequential_operation_admission(x, side_effect_class=OperationSideEffectClass.EXTERNAL_MUTATION)
        current = self.access.authorize()
        _require(current.grant_id == technical.grant_id and
                 self._approval(request.release, request.decision_ref, current) == approval,
                 "release access or approval changed before dispatch")
        # The registered service owns the atomic effect-boundary revalidation
        # and operation fence. Never map caller data to executable commands.
        if action == "prepare":
            self.service.prepare(request, x)
        elif action == "switch":
            self.service.switch(request, x)
        elif action == "rollback":
            self.service.rollback(request, x)

    def observe(self, release):
        self._check_release(release)
        self.access.authorize()
        return self.service.observe(release)

    def operation_result(self, request):
        self._check_request(request)
        self.access.authorize()
        return self.service.operation_result(request)

    def reconcile_pre_effect(self, request):
        """Explicit native reconciliation only; ordinary status reads stay reads.

        The native service must produce the authentic fenced outcome. AWM's
        next ordinary reconcile reads that same durable result. This binding
        never creates a receipt or infers cancellation from a missing result.
        """
        self._check_request(request)
        self.access.authorize()
        return self.service.reconcile_pre_effect(request)

    def verify_first_cycle(self, request, after: str):
        _require(self._check_request(request) == "switch", "receipt verification requires exact switch")
        self.access.authorize()
        return self.service.verify_first_cycle(request, after)
