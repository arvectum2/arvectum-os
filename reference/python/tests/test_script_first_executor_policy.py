"""SF-042: v2 policy projection stays descriptive and fails closed."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from datetime import date, timedelta
import unittest

from arvectum_os_ref.executor_policy_reference import (
    ExceptionReviewState, ExecutorExceptionProposal, ExecutorFixtureScope,
    ExecutorPolicyProjectionError, ExecutorPolicySource,
    inspect_executor_exception, preflight_executor_fixture, project_executor_policy_v2,
)
from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.governed_execution import GovernedGateKind
from arvectum_os_ref.identity import Identity
from arvectum_os_ref.reference_fixture_selection import FixtureSelectionState
from arvectum_os_ref.security import OrganizationScope
from test_script_first_fixture_selection import NOW, fixture_contract, held_fixture_review


def policy_source_fixture():
    return {
        "version": 2, "repository": "arvectum2/arvectum-os", "mode": "roadmap_executor",
        "sources": {
            "current_task": ".agent/current-task.yaml",
            "execution_queue": ".agent/execution-queue.yaml",
            "canonical_roadmap": "docs/roadmap/ROADMAP.md",
            "constitution": "docs/constitution/CONSTITUTION.md",
            "rfc_index": "docs/rfc/README.md",
        },
        "selection": {
            "dependencies_must_be_satisfied": True, "executor_may_reorder_queue": False,
            "executor_may_change_authority_class": False, "executor_may_create_new_priorities": False,
        },
        "company_authority_gate": {
            "authority_mode": "AM-4", "required_for_automatic_merge": True,
            "fail_closed_if_authority_missing_unavailable_revoked_superseded_or_review_due": True,
            "mandatory_review_deadline": "2026-10-14", "fail_closed_mode": "REVIEW",
        },
    }


class ExecutorPolicyProjectionTests(unittest.TestCase):
    def setUp(self):
        self.source = ExecutorPolicySource(revision="a" * 40, sha256="1" * 64)
        self.scope = ExecutorFixtureScope(
            organization=OrganizationScope(Identity("organization", "fictional-policy", "platform")),
            operation_name="fictional.inspect",
        )

    def project(self, raw):
        return project_executor_policy_v2(raw, source=self.source, scope=self.scope)

    def test_legacy_v2_is_projected_without_mutating_source_or_granting_permission(self):
        raw = policy_source_fixture()
        before = deepcopy(raw)
        report = self.project(raw)
        self.assertEqual(raw, before)
        self.assertEqual((report.executor_policy_version, report.schema_version), (2, 1))
        self.assertEqual((report.source, report.scope), (self.source, self.scope))
        self.assertEqual(report.authority_review_due, date(2026, 10, 14))
        self.assertEqual(report.precedence[:3], ("constitution", "accepted_rfc", "accepted_adr"))
        self.assertEqual(report.fail_closed_mode, "REVIEW")
        self.assertEqual(report.exception_refs, ())
        self.assertIn("no-authority-escalation", report.conditions)
        self.assertFalse(hasattr(report, "can_proceed"))
        with self.assertRaises(FrozenInstanceError):
            report.fail_closed_mode = "ALLOW"

    def test_unknown_version_source_and_environment_do_not_project(self):
        with self.assertRaises(ExecutorPolicyProjectionError):
            self.project({**policy_source_fixture(), "version": 3})
        with self.assertRaises(ExecutorPolicyProjectionError):
            replace(self.source, sha256="not-a-digest")
        with self.assertRaises(ExecutorPolicyProjectionError):
            replace(self.scope, environment="production")

    def test_weakened_rules_unknown_precedence_exception_or_date_fail_closed(self):
        for section, key, value in (
            ("sources", "constitution", "fictional-overriding-source"),
            ("selection", "dependencies_must_be_satisfied", False),
            ("selection", "executor_may_change_authority_class", True),
            ("selection", "executor_may_create_new_priorities", True),
            ("company_authority_gate", "fail_closed_mode", "ALLOW"),
            ("company_authority_gate", "mandatory_review_deadline", "2030-1-1"),
            ("company_authority_gate", "authority_mode", "unknown"),
            (None, "precedence", ["allow-override"]),
            (None, "exceptions", [{"claimed": "allowed"}]),
        ):
            with self.subTest(key=key):
                raw = policy_source_fixture()
                (raw if section is None else raw[section])[key] = value
                with self.assertRaises(ExecutorPolicyProjectionError):
                    self.project(raw)

class ExecutorFixturePreflightTests(unittest.TestCase):
    def setUp(self):
        self.review = held_fixture_review()
        self.candidate = fixture_contract()
        self.scope = ExecutorFixtureScope(
            organization=self.review.request.organization,
            operation_name=self.review.request.operation_name,
        )
        # Independently produced typed views of the known fictional input;
        # no signature, new grant or source retrieval is asserted by the test.
        self.source = ExecutorPolicySource(revision="a" * 40, sha256="1" * 64)
        self.current = project_executor_policy_v2(
            policy_source_fixture(), source=self.source, scope=self.scope,
        )
        self.held_policy = project_executor_policy_v2(
            policy_source_fixture(), source=self.source, scope=self.scope,
        )

    def preflight(self, **overrides):
        data = dict(
            current_policy=self.current, independently_held_policy=self.held_policy,
            request=self.review.request, held_review=self.review, now=NOW,
        )
        data.update(overrides)
        return preflight_executor_fixture((self.candidate,), **data)

    def test_exact_policy_with_current_stock_gates_matches_without_permission_object(self):
        result = self.preflight()
        self.assertEqual(result.state, FixtureSelectionState.MATCHED)
        self.assertEqual(result.contract_version, self.review.execution.product_contract)
        self.assertFalse(hasattr(result, "permission"))

    def test_denial_and_unknown_gate_remain_distinct(self):
        deny = held_fixture_review(deny=GovernedGateKind.AUTHORIZATION)
        conflict = replace(self.review, decisions=(self.review.decisions[0], deny.decisions[0]))
        for review, expected in (
            (deny, FixtureSelectionState.DENIED),
            (None, FixtureSelectionState.HOLD),
            (replace(self.review, decisions=()), FixtureSelectionState.HOLD),
            (conflict, FixtureSelectionState.HOLD),
        ):
            with self.subTest(expected=expected):
                out = self.preflight(held_review=review)
                self.assertEqual(out.state, expected)
                self.assertIsNone(out.contract_version)

    def test_unknown_or_conflicting_policy_holds_even_with_stock_allow(self):
        wrong_scope = replace(self.current, scope=replace(self.scope, operation_name="fictional.other"))
        changed_same_source = replace(self.current, authority_review_due=date(2030, 1, 1))
        exception = replace(self.current, exception_refs=("fictional-unknown-exception",))
        for args in (
            {"independently_held_policy": None},
            {"current_policy": changed_same_source},
            {"current_policy": wrong_scope, "independently_held_policy": wrong_scope},
            {"current_policy": exception, "independently_held_policy": exception},
            {"now": self.review.expires_at},
        ):
            with self.subTest(args=tuple(args)):
                self.assertEqual(self.preflight(**args).state, FixtureSelectionState.HOLD)

class ExecutorExceptionEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.org = OrganizationScope(Identity("organization", "fictional-policy", "platform"))
        self.scope = ExecutorFixtureScope(organization=self.org, operation_name="fictional.inspect")
        self.source = ExecutorPolicySource(revision="a" * 40, sha256="1" * 64)
        self.policy = project_executor_policy_v2(
            policy_source_fixture(), source=self.source, scope=self.scope,
        )
        self.authority = GovernedVersionPin(
            Identity("decision", "fictional-exception-review", "fictional-policy"),
            Identity("decision-version", "fictional-exception-review-v1", "fictional-policy"),
            "example.fixture-exception-basis", "fictional/local-scope",
        )
        self.proposal = ExecutorExceptionProposal(
            policy_source=self.source, scope=self.scope, authority_ref=self.authority,
            rationale="Fictional review case, no execution authority.",
            effective_from=NOW - timedelta(seconds=1), expires_at=NOW + timedelta(seconds=1),
            escalation_role=Identity("governance-role", "fictional-authorized-reviewer", "fictional-policy"),
        )

    def inspect(self, proposal, **overrides):
        args = dict(policy=self.policy, independently_held_authority=self.authority, now=NOW)
        args.update(overrides)
        return inspect_executor_exception(proposal, **args)

    def test_valid_current_exception_only_requests_review(self):
        result = self.inspect(self.proposal)
        self.assertEqual(result.state, ExceptionReviewState.REVIEW_REQUIRED)
        self.assertEqual(result.escalation_role, self.proposal.escalation_role)
        self.assertFalse(hasattr(result, "permission"))
        self.assertEqual(self.policy.exception_refs, ())

    def test_missing_future_or_expired_exception_holds(self):
        for candidate, overrides, why in (
            (None, {}, "missing-exception"),
            (self.proposal, {"now": self.proposal.expires_at}, "exception-outside-effective-window"),
            (self.proposal, {"now": self.proposal.effective_from - timedelta(seconds=1)},
             "exception-outside-effective-window"),
            (self.proposal, {"now": NOW.replace(tzinfo=None)}, "exception-outside-effective-window"),
        ):
            with self.subTest(reason=why):
                result = self.inspect(candidate, **overrides)
                self.assertEqual(result.state, ExceptionReviewState.HOLD)
                self.assertEqual(result.reason, why)

    def test_unverified_authority_mismatched_scope_or_role_holds(self):
        wrong_pin = replace(self.authority, version_id=Identity(
            "decision-version", "fictional-other-v2", "fictional-policy",
        ))
        for candidate, overrides in (
            (self.proposal, {"independently_held_authority": None}),
            (self.proposal, {"independently_held_authority": wrong_pin}),
            (replace(self.proposal, scope=replace(self.scope, operation_name="other")), {}),
            (replace(self.proposal, rationale=" "), {}),
            (replace(self.proposal, escalation_role=Identity("governance-role", "reviewer", "other")), {}),
        ):
            with self.subTest(candidate=candidate):
                result = self.inspect(candidate, **overrides)
                self.assertEqual(result.state, ExceptionReviewState.HOLD)
                self.assertIsNone(result.escalation_role)
