"""SF-045 integration of policy preflight, held gates and stock fixture consumption."""
from dataclasses import replace
from datetime import timedelta
import unittest
from unittest.mock import patch

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.executor_policy_reference import (
    ExceptionReviewState,
    ExecutorExceptionProposal,
    ExecutorFixtureScope,
    ExecutorPolicySource,
    inspect_executor_exception,
    preflight_executor_fixture,
    project_executor_policy_v2,
)
from arvectum_os_ref.governed_execution import GovernedGateKind
from arvectum_os_ref.identity import Identity
from arvectum_os_ref.reference_fixture_selection import FixtureSelectionState
from arvectum_os_ref.security import OrganizationScope
from test_script_first_executor_policy import policy_source_fixture
from test_script_first_fixture_execution import _fixture_inputs, _input_record, _inspect_one_fixture
from test_script_first_fixture_selection import NOW, _id, fixture_contract, held_fixture_review


class PolicyRegressionAgainstStockFixtureTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.constraints = _fixture_inputs()
        self.input = _input_record(self.manifest, self.constraints)
        self.review = held_fixture_review(material_inputs=(self.input,))
        self.candidate = fixture_contract()
        req = self.review.request
        scope = ExecutorFixtureScope(organization=req.organization, operation_name=req.operation_name)
        source = ExecutorPolicySource(revision="a" * 40, sha256="1" * 64)
        self.policy = project_executor_policy_v2(policy_source_fixture(), source=source, scope=scope)
        self.independent = project_executor_policy_v2(policy_source_fixture(), source=source, scope=scope)

    def run_guarded(self, *, current=None, held_policy=None, review=None, now=NOW):
        current = self.policy if current is None else current
        held_policy = self.independent if held_policy is None else held_policy
        review = self.review if review is None else review
        outcome = preflight_executor_fixture(
            (self.candidate,), current_policy=current, independently_held_policy=held_policy,
            request=self.review.request, held_review=review, now=now,
        )
        if outcome.state is not FixtureSelectionState.MATCHED:
            return outcome, None
        value = _inspect_one_fixture(self.candidate, held=review, input_record=self.input,
                                     manifest=self.manifest, constraints=self.constraints)
        return outcome, value

    def test_only_current_policy_and_stock_gates_reach_stock_fixture(self):
        outcome, real_view = self.run_guarded()
        self.assertEqual(outcome.state, FixtureSelectionState.MATCHED)
        self.assertTrue(real_view.complete)
        self.assertEqual(len(real_view.evidence), 5)
        self.assertEqual(real_view.execution_subject_id, self.manifest.execution_subject_id)

    def test_conflicting_stale_or_cross_scope_evidence_never_reaches_consumption(self):
        deny = held_fixture_review(deny=GovernedGateKind.AUTHORIZATION, material_inputs=(self.input,))
        conflict = replace(self.review, decisions=(self.review.decisions[0], deny.decisions[0]))
        stale_policy = replace(self.policy, source=replace(self.policy.source, revision="b" * 40))
        foreign = replace(self.policy, scope=replace(
            self.policy.scope, organization=OrganizationScope(Identity("organization", "fictional-foreign", "platform")),
        ))
        with patch("test_script_first_fixture_execution.consume_reconstruction",
                   side_effect=AssertionError("control bypass reached consumption")) as consume:
            for kwargs in (
                {"review": conflict}, {"current": stale_policy}, {"now": self.review.expires_at},
                {"current": foreign, "held_policy": foreign},
            ):
                with self.subTest(keys=tuple(kwargs)):
                    outcome, value = self.run_guarded(**kwargs)
                    self.assertEqual(outcome.state, FixtureSelectionState.HOLD)
                    self.assertIsNone(value)
            outcome, value = self.run_guarded(review=deny)
            self.assertEqual(outcome.state, FixtureSelectionState.DENIED)
            self.assertIsNone(value)
            consume.assert_not_called()

    def test_expired_or_review_only_exception_cannot_feed_preflight(self):
        basis = GovernedVersionPin(
            _id("fictional-decision", "exception-basis"), _id("fictional-decision-version", "basis-v1"),
            "example.exception-review-basis", "fictional/exception-review",
        )
        proposed = ExecutorExceptionProposal(
            policy_source=self.policy.source, scope=self.policy.scope, authority_ref=basis,
            rationale="Fictional exception review only; no grant.",
            effective_from=NOW - timedelta(seconds=1), expires_at=NOW,
            escalation_role=_id("governance-role", "fictional-owner-review"),
        )
        current_proposal = replace(proposed, expires_at=NOW + timedelta(seconds=1))
        injected = replace(self.policy, exception_refs=("fictional-exception",))
        with patch("test_script_first_fixture_execution.consume_reconstruction",
                   side_effect=AssertionError("exception triggered consumption")) as consume:
            for proposal, state in ((proposed, ExceptionReviewState.HOLD),
                                    (current_proposal, ExceptionReviewState.REVIEW_REQUIRED)):
                result = inspect_executor_exception(
                    proposal, policy=self.policy, independently_held_authority=basis, now=NOW,
                )
                self.assertEqual(result.state, state)
                outcome, value = self.run_guarded(current=injected, held_policy=injected)
                self.assertEqual(outcome.state, FixtureSelectionState.HOLD)
                self.assertIsNone(value)
            consume.assert_not_called()
