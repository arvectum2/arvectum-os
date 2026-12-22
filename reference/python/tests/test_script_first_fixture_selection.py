"""SF-033: pure selection using independently held synthetic source and gates."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from arvectum_os_ref.cross_capability_enforcement import AccessRequest
from arvectum_os_ref.governed_execution import (
    GovernedGateKind,
    GovernedGateOutcome,
    await_required_gates,
    build_governed_gate_decision,
    start_governed_execution,
)
from arvectum_os_ref.identity import Identity
from arvectum_os_ref.product_capability_consumption import CapabilityConsumptionRequest
from arvectum_os_ref.reference_fixture_selection import (
    FixtureSelectionState,
    HeldFixtureReview,
    select_reference_fixture,
)
from arvectum_os_ref.security import ActorContext, OrganizationScope, Principal
from arvectum_os_ref.workflow import WorkflowDefinition, WorkflowOperation
from evidence_extension_ref.contract import build_p5_09_product_contract
from test_script_first_fixture_metadata import synthetic_fixture_method


FICTIONAL_SCOPE = "sf-selection-fixture"
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
NOW = START + timedelta(seconds=4)


def _id(namespace, value):
    return Identity(namespace, value, FICTIONAL_SCOPE)


def fixture_contract():
    actor = ActorContext(
        Principal(Identity("principal", "fixture-operator", "platform")),
        OrganizationScope(Identity("organization", FICTIONAL_SCOPE, "platform")),
    )
    stock = build_p5_09_product_contract(actor=actor, created_at=START)
    record = replace(stock.record, version_id=_id("product-contract-version", "sf-synthetic-v1"))
    op = replace(stock.operations[0], reference_fixture_method=synthetic_fixture_method())
    return replace(stock, record=record, operations=(op,))


def held_fixture_review(*, deny=None, material_inputs=(), with_created=False):
    contract = fixture_contract()  # independent fixture builder, never passed a candidate
    actor = contract.record.creation_actor
    op, = contract.operations
    dependency, = contract.dependencies
    access = AccessRequest(actor, "fixture-audit", "read", ("internal",))
    request = CapabilityConsumptionRequest(
        organization=contract.organization,
        product_id=contract.product_id,
        product_version=contract.product_version,
        dependency_id=op.dependency_id,
        dependency_contract_version=dependency.contract_version,
        operation_name=op.operation_name,
        access=access,
    )
    workflow_record = replace(
        contract.record,
        subject_id=_id("workflow-subject", "fixture-audit"),
        version_id=_id("workflow-version", "fixture-audit-v1"),
        semantic_type="platform.workflow", authority_scope="platform.workflow/definition",
        schema_version="1", lifecycle_status="Approved", payload=(),
    )
    workflow = WorkflowDefinition(
        workflow_record,
        (WorkflowOperation(op.operation_name, contract.record.subject_id,
                           contract.record.semantic_type, op.side_effect_classes),),
    )
    created = start_governed_execution(
        organization=contract.organization, actor=actor, workflow=workflow,
        operation_name=op.operation_name, material_inputs=(contract.record, *material_inputs),
        required_gates=op.required_gates,
        execution_id=_id("execution", "fictional-selection"),
        version_id=_id("execution-version", "fictional-created"), created_at=START,
        product_contract=contract.version_pin,
    )
    awaiting = await_required_gates(
        created, version_id=_id("execution-version", "fictional-awaiting"),
        actor=actor, created_at=START + timedelta(seconds=1),
    )
    reviewer = ActorContext(
        Principal(Identity("principal", "fixture-decision-source", "platform")),
        actor.organization,
    )
    decisions = tuple(
        build_governed_gate_decision(
            execution=awaiting, kind=gate,
            outcome=GovernedGateOutcome.DENY if gate is deny else GovernedGateOutcome.ALLOW,
            decision_actor=reviewer, basis_ref=_id("test-basis", gate.value),
            decision_id=_id("decision", gate.value), version_id=_id("decision-version", gate.value),
            created_at=START + timedelta(seconds=2),
        )
        for gate in op.required_gates
    )
    review = HeldFixtureReview(
        contract=contract, request=request, execution=awaiting, decisions=decisions,
        expires_at=START + timedelta(seconds=10),
    )
    return (review, created) if with_created else review


class ReferenceFixtureSelectionTests(unittest.TestCase):
    def setUp(self):
        self.held = held_fixture_review()
        self.candidate = fixture_contract()

    def pick(self, *candidates, **overrides):
        args = dict(request=self.held.request, held=self.held, now=NOW)
        args.update(overrides)
        return select_reference_fixture(candidates, **args)

    def test_independent_exact_match_does_not_call_reconstruction(self):
        self.assertIsNot(self.candidate, self.held.contract)
        with patch("arvectum_os_ref.audit_reconstruction_support.reconstruct_audit_view",
                   side_effect=AssertionError("selector must not execute")) as action:
            result = self.pick(self.candidate)
        action.assert_not_called()
        self.assertEqual(result.state, FixtureSelectionState.MATCHED)
        self.assertEqual(result.contract_version, self.held.execution.product_contract)

    def test_absent_and_ambiguous_have_no_contract(self):
        for candidates, want in (((), FixtureSelectionState.ABSENT),
                                 ((self.candidate, self.candidate), FixtureSelectionState.AMBIGUOUS)):
            result = self.pick(*candidates)
            self.assertEqual(result.state, want)
            self.assertIsNone(result.contract_version)

    def test_same_version_different_content_and_unreviewed_hold(self):
        op, = self.candidate.operations
        altered = replace(self.candidate, operations=(replace(
            op, reference_fixture_method=replace(op.reference_fixture_method, purpose="changed"),
        ),))
        self.assertEqual(altered.version_pin, self.candidate.version_pin)
        for candidates, overrides in (((altered,), {}), ((self.candidate,), {"held": None})):
            self.assertEqual(self.pick(*candidates, **overrides).state, FixtureSelectionState.HOLD)

    def test_expired_or_missing_or_foreign_gate_not_selected(self):
        wrong_request = replace(self.held.request, access=replace(
            self.held.request.access, purpose="other-purpose",
        ))
        future = replace(self.held.decisions[0], record=replace(
            self.held.decisions[0].record, created_at=NOW + timedelta(seconds=1),
        ))
        for args in (
            {"now": self.held.expires_at},
            {"request": wrong_request},
            {"held": replace(self.held, decisions=self.held.decisions[:1])},
            {"held": replace(self.held, decisions=(future, self.held.decisions[1]))},
            {"held": replace(self.held, decisions=self.held.decisions[:1] * 2)},
        ):
            with self.subTest(args=tuple(args)):
                self.assertEqual(self.pick(self.candidate, **args).state, FixtureSelectionState.HOLD)

    def test_foreign_execution_gate_and_nonread_request_fail_closed(self):
        prior = self.held.decisions[0]
        foreign_execution = replace(
            self.held.execution, record=replace(
                self.held.execution.record, version_id=_id("execution-version", "foreign-awaiting"),
            ),
        )
        foreign = build_governed_gate_decision(
            execution=foreign_execution, kind=prior.kind, outcome=prior.outcome,
            decision_actor=prior.record.creation_actor, basis_ref=prior.basis_ref,
            decision_id=prior.record.subject_id, version_id=prior.record.version_id,
            created_at=prior.record.created_at,
        )
        foreign_held = replace(self.held, decisions=(foreign, self.held.decisions[1]))
        self.assertEqual(self.pick(self.candidate, held=foreign_held).state, FixtureSelectionState.HOLD)
        write_request = replace(self.held.request, access=replace(
            self.held.request.access, required_right="write",
        ))
        self.assertEqual(self.pick(
            self.candidate, request=write_request, held=replace(self.held, request=write_request),
        ).state, FixtureSelectionState.HOLD)

    def test_exact_denial_precedes_method_matching(self):
        denied = held_fixture_review(deny=GovernedGateKind.DATA_GOVERNANCE)
        result = self.pick(self.candidate, self.candidate, held=denied)
        self.assertEqual(result.state, FixtureSelectionState.DENIED)
        self.assertIsNone(result.contract_version)
