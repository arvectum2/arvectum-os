"""Use stock temporary P7.04 grants and actual P2.04 execution objects.

Authority and service fixtures are deliberately isolated test-only bindings.
No access store, credential, decision or service from a real device is used.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from enum import Enum
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import p7_04_persistent_access as p704
from arvectum_os_ref.canonical import AuthorityMode, CanonicalRecord
from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.governed_execution import (
    GovernedGateKind, GovernedGateOutcome, admit_ready_execution, await_required_gates,
    build_governed_gate_decision, start_governed_execution,
)
from arvectum_os_ref.identity import Identity
from arvectum_os_ref.security import ActorContext, OrganizationScope, Principal
from arvectum_os_ref.workflow import OperationSideEffectClass, WorkflowDefinition, WorkflowOperation
from awm_homepage_release_ref.native_provider import (
    ACTIONS, OPERATION, RESOURCE, SCOPE, REQUIRED_GATES, ApprovalBinding, ExecutionBinding,
    NativeReleaseProvider, P704ReleaseAccess, ReleaseUnavailable, canonical_decision_ref,
)
from workspace_app.access import AccessContext


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


@dataclass(frozen=True)
class Pair:
    renderer_sha256: str
    reader_sha256: str


@dataclass(frozen=True)
class Release:
    review_sha256: str
    previous: Pair
    candidate: Pair


class Action(str, Enum):
    PREPARE = "prepare"
    SWITCH = "switch"
    ROLLBACK = "rollback"


@dataclass(frozen=True)
class Request:
    release: Release
    decision_ref: str
    action: Action
    operation_id: str


class AuthorityFixture:
    def __init__(self):
        self.approval = None
        self.execution = None

    def current_approval(self, ref):
        return self.approval

    def current_execution(self, op):
        return self.execution


class ServiceFixture:
    def __init__(self):
        self.sent = []
        self.reads = []

    def prepare(self, r, x):
        self.sent.append(("prepare", r, x))

    def switch(self, r, x):
        self.sent.append(("switch", r, x))

    def rollback(self, r, x):
        self.sent.append(("rollback", r, x))

    def observe(self, release):
        self.reads.append("observe")
        return "fixture snapshot"

    def operation_result(self, request):
        self.reads.append("operation_result")
        return "fixture result"

    def reconcile_pre_effect(self, request):
        self.reads.append("reconcile_pre_effect")
        return "fixture native fence result"

    def verify_first_cycle(self, request, after):
        self.reads.append("verify_first_cycle")
        return "fixture receipt"


class NativeProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "runtime"
        self.org = Identity("organization", "fixture-org", "platform")
        self.owner = self.ident("principal", "fixture-human")
        self.actor = ActorContext(Principal(self.owner), OrganizationScope(self.org))
        self.now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        p704.initialize_access_store(self.root, self.org)
        p704.register_principal(self.root, self.owner, kind="human")
        # Synthetic credential, grant and decisions in disposable fixture only.
        issued = p704.issue_credential(self.root, self.owner)
        self.access_context = AccessContext(self.org, self.owner, "human",
                                            issued["credential_id"], "fixture-workspace-grant")
        self.access = P704ReleaseAccess(self.root, self.access_context, Path(issued["secret_path"]))
        self.grant = p704.grant_access(self.root, self.owner, operation=OPERATION, resource=RESOURCE)
        old, new = {"renderer_sha256": digest("old-renderer"), "reader_sha256": digest("old-reader")}, {
            "renderer_sha256": digest("new-renderer"), "reader_sha256": digest("new-reader")}
        self.review = {"schema": "awm.homepage.paired-release-review/1", "previous": old,
                       "candidate": new, "rollback_reference": old.copy(), "mode": "OFFLINE_REVIEW_ONLY",
                       "activation": False, "compatibility_verified": False, "authority_verified": False}
        self.review["release_review_sha256"] = digest(json.dumps(self.review, sort_keys=True, separators=(",", ":")))
        self.release = Release(self.review["release_review_sha256"], Pair(**old), Pair(**new))
        self.decision = self.ident("approval-version", "fixture-decision-v1")
        self.org_basis = self.ident("authority-version", "fixture-owner-basis")
        self.auth_basis = self.ident("access-evidence", "fixture-current-grant-basis")
        self.material = self.record("review", "awm.homepage.release-review", {
            "review_sha256": self.release.review_sha256,
            "previous_renderer_sha256": self.release.previous.renderer_sha256,
            "previous_reader_sha256": self.release.previous.reader_sha256,
            "candidate_renderer_sha256": self.release.candidate.renderer_sha256,
            "candidate_reader_sha256": self.release.candidate.reader_sha256,
        })
        self.contract = self.record("contract", "platform.product-contract", {}, "Provisional",
                                    "platform.product-contract/boundary")
        self.workflow = WorkflowDefinition(
            record=self.record("workflow", "platform.workflow", {}, "Approved", "platform.workflow/definition"),
            operations=tuple(WorkflowOperation(OPERATION + "." + a.value, self.material.subject_id,
                                               self.material.semantic_type, (OperationSideEffectClass.EXTERNAL_MUTATION,))
                             for a in Action),
        )
        self.authority = AuthorityFixture()
        self.service = ServiceFixture()
        self.authority.approval = ApprovalBinding(
            self.material, self.decision, self.org_basis, GovernedVersionPin.from_record(self.contract),
            GovernedVersionPin.from_record(self.workflow.record), self.owner, self.org,
            self.grant, self.now + timedelta(hours=1), ACTIONS,
        )
        self.provider = NativeReleaseProvider(review=self.review, access=self.access,
                                              authority=self.authority, service=self.service, clock=lambda: self.now)

    def ident(self, namespace, value):
        return Identity(namespace, value, self.org.value)

    def record(self, key, semantic, payload, lifecycle="Active", scope=SCOPE):
        return CanonicalRecord(
            subject_id=self.ident("subject", key), version_id=self.ident("version", key + "-v1"),
            semantic_type=semantic, schema_version="1", organization=OrganizationScope(self.org),
            authority_mode=AuthorityMode.NATIVE, authority_scope=scope, accountable_owner_id=self.owner,
            creation_actor=self.actor, created_at=self.now, provenance_refs=(self.owner,),
            integrity_metadata=(("representation", "fixture"),), payload=tuple(payload.items()),
            lifecycle_status=lifecycle, predecessor_version_id=None,
        )

    def request(self, action):
        ref = canonical_decision_ref(self.decision)
        op_id = digest(json.dumps(["awm.homepage.release-operation/1", self.release.review_sha256,
                                   digest(ref), action.value], separators=(",", ":")))
        return Request(self.release, ref, action, op_id)

    def ready(self, request, *, gates=None, approval_basis=None, contract=None, operation=None,
              changed_command=None, auth_basis=None):
        command = self.record("command-" + request.action.value, "awm.homepage.release-operation", {
            "review_sha256": self.release.review_sha256,
            "operation_id": changed_command or request.operation_id,
            "action": request.action.value, "decision_ref": request.decision_ref,
        })
        required = tuple(gates) if gates is not None else tuple(GovernedGateKind)
        context = start_governed_execution(
            organization=OrganizationScope(self.org), actor=self.actor, workflow=self.workflow,
            operation_name=operation or OPERATION + "." + request.action.value,
            material_inputs=(self.material, command), required_gates=required,
            execution_id=self.ident("execution", request.operation_id), version_id=self.ident("execution-version", "created"),
            created_at=self.now, product_contract=contract or GovernedVersionPin.from_record(self.contract),
        )
        awaiting = await_required_gates(context, version_id=self.ident("execution-version", "awaiting"),
                                        actor=self.actor, created_at=self.now)
        bases = {
            GovernedGateKind.AUTHORIZATION: auth_basis or self.auth_basis,
            GovernedGateKind.ORGANIZATIONAL_AUTHORITY: self.org_basis,
            GovernedGateKind.CONSEQUENTIAL_APPROVAL: approval_basis or self.decision,
        }
        decisions = tuple(build_governed_gate_decision(
            execution=awaiting, kind=kind, outcome=GovernedGateOutcome.ALLOW, decision_actor=self.actor,
            basis_ref=bases.get(kind, self.ident("basis", kind.value)),
            decision_id=self.ident("gate", kind.value), version_id=self.ident("gate-version", kind.value),
            created_at=self.now,
        ) for kind in required)
        ready = admit_ready_execution(awaiting, decisions=decisions, version_id=self.ident("execution-version", "ready"),
                                       actor=self.actor, created_at=self.now)
        self.authority.execution = ExecutionBinding(ready, command, self.auth_basis, self.grant)
        return self.authority.execution

    def test_real_stock_authorization_and_all_three_fixed_actions(self):
        self.provider.validate_decision(self.release, canonical_decision_ref(self.decision))
        for action in Action:
            req = self.request(action)
            self.ready(req)
            self.provider.dispatch(req)
        self.assertEqual([item[0] for item in self.service.sent], [a.value for a in Action])

    def test_other_product_grant_does_not_allow_release(self):
        p704.revoke_grant(self.root, self.grant)
        p704.grant_access(self.root, self.owner, operation="workspace.open", resource="productive-workspace")
        self.ready(self.request(Action.PREPARE))
        with self.assertRaises(ReleaseUnavailable):
            self.provider.dispatch(self.request(Action.PREPARE))
        self.assertEqual(self.service.sent, [])

    def test_existing_grant_is_not_owner_decision(self):
        self.authority.approval = None
        with self.assertRaises(ReleaseUnavailable):
            self.provider.validate_decision(self.release, canonical_decision_ref(self.decision))
        self.assertEqual(self.service.sent, [])

    def test_access_grant_must_remain_current(self):
        req = self.request(Action.SWITCH)
        self.ready(req)
        self.provider.validate_decision(self.release, canonical_decision_ref(self.decision))
        p704.revoke_grant(self.root, self.grant)
        with self.assertRaises(ReleaseUnavailable):
            self.provider.dispatch(req)
        self.assertEqual(self.service.sent, [])

    def test_wrong_review_hash_or_action_operation_id_rejected(self):
        req = self.request(Action.PREPARE)
        for wrong in (replace(req, operation_id="wrong"), replace(req, action=Action.ROLLBACK),
                      replace(req, release=replace(req.release, candidate=req.release.previous))):
            with self.subTest(wrong=wrong):
                with self.assertRaises(ReleaseUnavailable):
                    self.provider.dispatch(wrong)
        self.assertEqual(self.service.sent, [])

    def test_expired_or_different_decision_cannot_dispatch(self):
        req = self.request(Action.PREPARE)
        self.ready(req)
        approval = self.authority.approval
        for wrong in (replace(approval, expires_at=self.now),
                      replace(approval, decision_version=self.ident("approval-version", "wrong")),
                      replace(approval, decision_version=self.ident("other-namespace", self.decision.value)),
                      replace(approval, actions=frozenset(("prepare",))),
                      replace(approval, authorization_grant_id="wrong")):
            self.authority.approval = wrong
            with self.assertRaises(ReleaseUnavailable):
                self.provider.dispatch(req)
        self.assertEqual(self.service.sent, [])

    def test_value_only_decision_reference_is_not_canonical(self):
        with self.assertRaises(ReleaseUnavailable):
            self.provider.validate_decision(self.release, self.decision.value)
        self.assertEqual(self.service.sent, [])
        req = self.request(Action.SWITCH)
        out_of_scope = canonical_decision_ref(Identity("approval-version", self.decision.value, "other-org"))
        for ref in (self.decision.value, out_of_scope, " " + req.decision_ref):
            operation_id = digest(json.dumps(["awm.homepage.release-operation/1", self.release.review_sha256,
                                              digest(ref), req.action.value], separators=(",", ":")))
            invalid = replace(req, decision_ref=ref, operation_id=operation_id)
            with self.assertRaises(ReleaseUnavailable):
                self.provider.operation_result(invalid)
            with self.assertRaises(ReleaseUnavailable):
                self.provider.reconcile_pre_effect(invalid)
            with self.assertRaises(ReleaseUnavailable):
                self.provider.verify_first_cycle(invalid, "after")
        self.assertEqual(self.service.reads, [])

    def test_wrong_governed_execution_action_material_or_approval_basis(self):
        req = self.request(Action.SWITCH)
        cases = (
            {"operation": OPERATION + ".prepare"},
            {"changed_command": digest("unrelated operation")},
            {"approval_basis": self.ident("approval-version", "wrong")},
            {"auth_basis": self.ident("basis", "wrong-grant")},
            {"gates": tuple(g for g in REQUIRED_GATES if g is not GovernedGateKind.ACTOR_ASSURANCE)},
        )
        for options in cases:
            with self.subTest(options=options):
                self.ready(req, **options)
                with self.assertRaises(ReleaseUnavailable):
                    self.provider.dispatch(req)
        self.assertEqual(self.service.sent, [])

    def test_wrong_product_contract_or_execution_grant(self):
        req = self.request(Action.PREPARE)
        other = self.record("other-contract", "platform.product-contract", {}, "Provisional",
                            "platform.product-contract/boundary")
        self.ready(req, contract=GovernedVersionPin.from_record(other))
        with self.assertRaises(ReleaseUnavailable):
            self.provider.dispatch(req)
        binding = self.ready(req)
        self.authority.execution = replace(binding, authorization_grant_id="wrong")
        with self.assertRaises(ReleaseUnavailable):
            self.provider.dispatch(req)
        self.assertEqual(self.service.sent, [])

    def test_readback_requires_current_access_not_new_approval(self):
        req = self.request(Action.SWITCH)
        self.authority.approval = None  # an expired decision never prevents a permitted readback
        self.assertEqual(self.provider.observe(self.release), "fixture snapshot")
        self.assertEqual(self.provider.operation_result(req), "fixture result")
        self.assertNotIn("reconcile_pre_effect", self.service.reads)
        self.assertEqual(self.provider.reconcile_pre_effect(req), "fixture native fence result")
        self.assertEqual(self.provider.verify_first_cycle(req, "after"), "fixture receipt")
        p704.revoke_grant(self.root, self.grant)
        with self.assertRaises(ReleaseUnavailable):
            self.provider.operation_result(req)
        with self.assertRaises(ReleaseUnavailable):
            self.provider.reconcile_pre_effect(req)
        self.assertEqual(self.service.sent, [])

    def test_no_grant_provisioned_by_provider(self):
        before = p704.load_access_store(self.root)
        self.provider.validate_decision(self.release, canonical_decision_ref(self.decision))
        req = self.request(Action.PREPARE)
        self.ready(req)
        self.provider.dispatch(req)
        self.assertEqual(p704.load_access_store(self.root), before)


if __name__ == "__main__":
    unittest.main()
