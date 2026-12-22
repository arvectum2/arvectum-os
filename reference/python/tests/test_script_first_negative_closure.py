"""SF-065: fixture-only negative regression across evidence, review and serial append."""
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.reference_closure_evidence import ReferenceEvidenceHold
from arvectum_os_ref.reference_independent_review import (
    HeldReferenceReviewAssignment, ReferenceReviewState, inspect_reference_independent_review,
)
from arvectum_os_ref.serial_task_reference import ReferenceTaskStatus, SerialTaskProjectionError, project_serial_task
from test_script_first_closure_evidence import fictional_closure_evidence
from test_script_first_fixture_selection import START, _id
import test_script_first_serial_task as serial


class NegativeReferenceClosureTests(unittest.TestCase):
    def setUp(self):
        self.serial = serial.SerialTaskTransitionTests()
        self.serial.setUp()
        source, work, manifest, (artifact, test, review), self.execution = fictional_closure_evidence(
            completed=True, material_inputs=(self.serial.active,), include_lineage=True,
        )
        self.technical = (artifact, test)
        self.held = ReferenceEvidenceHold(
            source, work, manifest, (("synthetic-output", "3" * 64),), ("synthetic-suite",),
            self.technical, START + timedelta(seconds=5), START + timedelta(seconds=10),
        )
        self.assignment = HeldReferenceReviewAssignment(
            GovernedVersionPin(_id("authority", "closure-reviewer"), _id("authority-version", "closure-reviewer-v1"),
                              "example.script-first-independent-review-authority",
                              "reference-fixture/closure-evidence", "Approved"),
            _id("governance-role", "closure-independent-reviewer"),
            review.creation_actor.actual_principal.principal_id, GovernedVersionPin.from_record(source),
            GovernedVersionPin.from_record(work.record), START + timedelta(seconds=6), START + timedelta(seconds=10),
        )
        self.review = replace(
            review, lifecycle_status="ALLOW", created_at=START + timedelta(seconds=7),
            provenance_refs=(*review.provenance_refs, artifact.version_id, test.version_id,
                             self.assignment.authority.version_id),
        )
        self.criterion = (self.serial.criterion_result(work),)
        self.candidate = replace(self.serial.closed_record(work, self.criterion),
                                 created_at=START + timedelta(seconds=8))

    def attempt(self, *, current_source, current_lineage, submitted, held_receipt, at):
        """Independently held fixture inputs; no application integration or write."""
        if current_source != self.held.source_revision:
            return "HOLD_OUTDATED_CANDIDATE", current_lineage
        result = inspect_reference_independent_review(
            held=self.held, technical_facts=self.technical, assignment=self.assignment,
            submitted=submitted, independently_held_decision=held_receipt, evaluated_at=at,
        )
        if result.state is not ReferenceReviewState.REVIEW_RECORDED:
            return result.state.value, current_lineage
        try:
            updated = self.serial.verify(
                current_lineage, self.candidate, completed_execution=self.execution,
                proposed_evidence=self.criterion, independently_held_evidence=self.criterion,
            )
        except SerialTaskProjectionError:
            return "HOLD_STOCK_TRANSITION", current_lineage
        return "FIXTURE_APPEND_READY", updated

    def test_only_current_independently_reviewed_fiction_can_reach_stock_append(self):
        original = self.serial.history
        args = dict(current_source=self.held.source_revision, current_lineage=original,
                    submitted=self.review, held_receipt=self.review, at=START + timedelta(seconds=8))
        new_source = replace(
            args["current_source"], version_id=_id("source-version", "new-proof-required"),
            payload=(("commit", "4" * 40), ("tree", "5" * 40)),
        )
        self_attestation = replace(self.review, creation_actor=self.held.execution.record.creation_actor)
        denied = replace(self.review, lifecycle_status="DENY")
        with patch.object(self.serial, "verify", wraps=self.serial.verify) as transition:
            for overrides, expected in (
                ({"submitted": None, "held_receipt": None}, "AWAIT_REVIEW"),
                ({"held_receipt": None}, "AWAIT_REVIEW"),
                ({"submitted": self_attestation, "held_receipt": self_attestation}, "HOLD_REVIEW"),
                ({"submitted": denied, "held_receipt": denied}, "REVIEW_REJECTED"),
                ({"current_source": new_source}, "HOLD_OUTDATED_CANDIDATE"),
                ({"at": self.held.expires_at}, "HOLD_EVIDENCE"),
            ):
                with self.subTest(expected=expected):
                    self.assertEqual(self.attempt(**(args | overrides)), (expected, original))
                    self.assertIs(original.head, self.serial.active)
            transition.assert_not_called()
            decision, changed = self.attempt(**args)
            self.assertEqual(decision, "FIXTURE_APPEND_READY")
            self.assertEqual(project_serial_task(changed.head, evidence=self.criterion).status, ReferenceTaskStatus.PASS)
            self.assertIs(original.head, self.serial.active)
            transition.assert_called_once()

        # An exact separate review cannot make an outdated task head current.
        blocked = self.serial.next_record(original.head, "new-block", "BLOCKED", 1.2)
        moved = self.serial.verify(original, blocked)
        resumed = self.serial.next_record(moved.head, "new-resume", "IN_PROGRESS", 1.3)
        moved = self.serial.verify(moved, resumed)
        self.assertEqual(self.attempt(**(args | {"current_lineage": moved})), ("HOLD_STOCK_TRANSITION", moved))
        self.assertIs(moved.head, resumed)
