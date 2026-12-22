"""SF-063 fictional independent acceptance is neither self-review nor DONE."""
from dataclasses import replace
from datetime import timedelta
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.reference_closure_evidence import ReferenceEvidenceHold
from arvectum_os_ref.reference_independent_review import (
    HeldReferenceReviewAssignment, ReferenceReviewState, inspect_reference_independent_review,
)
from arvectum_os_ref.serial_task_checkpoint import CheckpointNextAction
from test_script_first_closure_evidence import fictional_closure_evidence
from test_script_first_fixture_selection import START, _id


class ReferenceIndependentReviewTests(unittest.TestCase):
    def setUp(self):
        source, work, manifest, (artifact, test, draft) = fictional_closure_evidence(completed=True)
        self.technical = (artifact, test)
        self.held = ReferenceEvidenceHold(
            source, work, manifest, (("synthetic-output", "3" * 64),), ("synthetic-suite",),
            self.technical, START + timedelta(seconds=5), START + timedelta(seconds=10),
        )
        self.assignment = HeldReferenceReviewAssignment(
            GovernedVersionPin(_id("authority", "fictional-reviewer"), _id("authority-version", "fictional-reviewer-v1"),
                               "example.script-first-independent-review-authority",
                               "reference-fixture/closure-evidence", "Approved"),
            _id("governance-role", "fictional-independent-reviewer"),
            draft.creation_actor.actual_principal.principal_id,
            GovernedVersionPin.from_record(source), GovernedVersionPin.from_record(work.record),
            START + timedelta(seconds=6), START + timedelta(seconds=10),
        )
        self.review = replace(
            draft, lifecycle_status="ALLOW", created_at=START + timedelta(seconds=7),
            provenance_refs=(*draft.provenance_refs, artifact.version_id, test.version_id,
                             self.assignment.authority.version_id),
        )
        self.at = START + timedelta(seconds=8)

    def inspect(self, **overrides):
        args = dict(held=self.held, technical_facts=self.technical, assignment=self.assignment,
                    submitted=self.review, independently_held_decision=self.review, evaluated_at=self.at)
        args.update(overrides)
        return inspect_reference_independent_review(**args)

    def test_no_independently_held_review_remains_waiting_not_done(self):
        for overrides in ({"submitted": None}, {"independently_held_decision": None}):
            result = self.inspect(**overrides)
            self.assertIs(result.state, ReferenceReviewState.AWAIT_REVIEW)
            self.assertEqual(result.state.value, CheckpointNextAction.AWAIT_REVIEW.value)
            self.assertEqual(result.authority, self.assignment.authority)
            self.assertIsNone(result.decision)
        pending = replace(self.review, lifecycle_status="PENDING")
        self.assertIs(self.inspect(submitted=pending, independently_held_decision=pending).state,
                      ReferenceReviewState.AWAIT_REVIEW)

    def test_exact_separate_authority_and_decision_are_recorded_not_permission(self):
        recorded = self.inspect()
        self.assertIs(recorded.state, ReferenceReviewState.REVIEW_RECORDED)
        self.assertEqual((recorded.authority, recorded.role, recorded.decision),
                         (self.assignment.authority, self.assignment.role, GovernedVersionPin.from_record(self.review)))
        self.assertFalse(hasattr(recorded, "can_close") or hasattr(recorded, "authorized"))
        denied = replace(self.review, lifecycle_status="DENY")
        self.assertIs(self.inspect(submitted=denied, independently_held_decision=denied).state,
                      ReferenceReviewState.REVIEW_REJECTED)

    def test_executor_cannot_certify_own_work_even_with_matching_receipt(self):
        executor = self.held.execution.record.creation_actor
        fake = replace(self.review, creation_actor=executor, accountable_owner_id=executor.actual_principal.principal_id)
        fake_assignment = replace(self.assignment, reviewer=executor.actual_principal.principal_id)
        actor = replace(self.review.creation_actor, represented_principal=executor.actual_principal)
        delegated = replace(self.review, creation_actor=actor)
        for review, assignment in ((fake, fake_assignment), (delegated, self.assignment), (fake, self.assignment)):
            with self.subTest(actor=review.creation_actor):
                self.assertIs(self.inspect(submitted=review, independently_held_decision=review,
                                           assignment=assignment).state, ReferenceReviewState.HOLD_REVIEW)

    def test_mismatched_or_stale_assignment_and_evidence_fail_closed(self):
        artifact, test = self.technical
        lacking_test = replace(self.review, provenance_refs=tuple(
            ref for ref in self.review.provenance_refs if ref != test.version_id
        ))
        older_receipt = replace(self.review, created_at=START + timedelta(seconds=5))
        fake_held = replace(self.review, accountable_owner_id=_id("principal", "different-holder"))
        for override in (
            {"assignment": None}, {"assignment": replace(self.assignment, expires_at=self.at)},
            {"assignment": replace(self.assignment, source=self.assignment.execution)},
            {"submitted": lacking_test, "independently_held_decision": lacking_test},
            {"submitted": older_receipt, "independently_held_decision": older_receipt},
            {"independently_held_decision": fake_held},
        ):
            with self.subTest(override=tuple(override)):
                self.assertIs(self.inspect(**override).state, ReferenceReviewState.HOLD_REVIEW)
        self.assertIs(self.inspect(technical_facts=(artifact,)).state, ReferenceReviewState.HOLD_EVIDENCE)
        self.assertIs(self.inspect(technical_facts=(*self.technical, self.review)).state,
                      ReferenceReviewState.HOLD_EVIDENCE)
