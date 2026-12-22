"""SF-053: exact next proposal on the already tested fictional reference lane."""
from dataclasses import replace
import unittest

from arvectum_os_ref.executor_policy_reference import (
    ExecutorFixtureScope, ExecutorPolicySource, project_executor_policy_v2,
)
from arvectum_os_ref.governed_execution import GovernedGateKind
from arvectum_os_ref.identity import Identity
from arvectum_os_ref.security import OrganizationScope
from arvectum_os_ref.serial_task_reference import project_serial_task
from arvectum_os_ref.serial_task_selection import (
    ReferenceQueueAuthority, SerialQueueCandidate, SerialSelectionState, select_next_reference_task,
)
from test_script_first_executor_policy import policy_source_fixture
from test_script_first_fixture_selection import NOW, fixture_contract, held_fixture_review
import test_script_first_serial_task as previous


class SerialTaskSelectionTests(unittest.TestCase):
    def setUp(self):
        f = previous.SerialTaskTransitionTests()
        f.setUp()
        execution = f.completed_execution()
        evidence = (f.criterion_result(execution.head()),)
        terminal = f.closed_record(execution.head(), evidence)
        closed = f.verify(f.history, terminal, proposed_evidence=evidence,
                          independently_held_evidence=evidence, completed_execution=execution).head
        self.closed = project_serial_task(closed, evidence=evidence)
        self.next_record = previous.fictional_task_record("next", predecessor=closed)
        next_view = project_serial_task(self.next_record, predecessor=closed)
        later = previous.fictional_task_record("later", predecessor=self.next_record)
        later_view = project_serial_task(later, predecessor=self.next_record)
        self.rows = tuple(
            SerialQueueCandidate(view, rank, ReferenceQueueAuthority.AUTO)
            for rank, view in enumerate((self.closed, next_view, later_view), 1)
        )
        self.review = held_fixture_review(material_inputs=(self.next_record,))
        self.org = self.review.request.organization
        fixture_scope = ExecutorFixtureScope(organization=self.org, operation_name=next_view.operation_name)
        fixture_source = ExecutorPolicySource(revision="a" * 40, sha256="1" * 64)
        self.policy = project_executor_policy_v2(policy_source_fixture(), scope=fixture_scope, source=fixture_source)
        self.independent_policy = project_executor_policy_v2(
            policy_source_fixture(), scope=fixture_scope, source=fixture_source,
        )
        self.transition_fixture = f

    def select(self, rows=None, **overrides):
        args = dict(
            organization=self.org, independently_held_order=self.rows, independently_reviewed_passes=(self.closed,),
            current_policy=self.policy, independently_held_policy=self.independent_policy,
            available_contracts=(fixture_contract(),), held_review=self.review, now=NOW,
        )
        args.update(overrides)
        return select_next_reference_task(self.rows if rows is None else rows, **args)

    def test_first_exact_eligible_task_is_stable_and_not_claimed(self):
        out = self.select()
        self.assertEqual(out.state, SerialSelectionState.NEXT)
        self.assertEqual(out.task, self.rows[1].task.task)
        self.assertEqual(self.select(tuple(reversed(self.rows))), out)
        self.assertFalse(hasattr(out, "lease"))
        self.assertEqual(self.rows[1].task.status.value, "OPEN")

    def test_held_predecessor_is_not_skipped_even_if_later_has_current_gates(self):
        f = self.transition_fixture
        blocked_record = f.next_record(f.active, "held", "BLOCKED", 2)
        held_head = f.verify(f.history, blocked_record).head
        dependent = previous.fictional_task_record("dependent", predecessor=held_head)
        rows = (
            SerialQueueCandidate(project_serial_task(held_head), 1, ReferenceQueueAuthority.AUTO),
            SerialQueueCandidate(project_serial_task(dependent, predecessor=held_head), 2, ReferenceQueueAuthority.AUTO),
        )
        review = held_fixture_review(material_inputs=(dependent,))
        out = self.select(rows, independently_held_order=rows, independently_reviewed_passes=(), held_review=review)
        self.assertEqual((out.state, out.reason, out.task),
                         (SerialSelectionState.HOLD, "earliest-task-held-or-needs-disposition", None))

    def test_declared_pass_priority_or_mismatched_held_order_is_not_authority(self):
        self.assertEqual(self.select(independently_reviewed_passes=()).reason, "declared-pass-not-separately-reviewed")
        duplicate_rank = (self.rows[0], self.rows[1], replace(self.rows[2], priority=2))
        self.assertEqual(self.select(duplicate_rank).reason, "ambiguous-priority-or-task")
        swapped = (self.rows[0], replace(self.rows[1], priority=3), replace(self.rows[2], priority=2))
        self.assertEqual(self.select(swapped).reason, "held-order-or-content-mismatch")

    def test_independently_reviewed_pass_after_earlier_open_blocks_whole_lane(self):
        earlier = previous.fictional_task_record("earlier-open")
        invalid_order = (
            SerialQueueCandidate(project_serial_task(earlier), 1, ReferenceQueueAuthority.AUTO),
            SerialQueueCandidate(self.closed, 2, ReferenceQueueAuthority.AUTO),
        )
        review = held_fixture_review(material_inputs=(earlier,))
        outcome = self.select(invalid_order, independently_held_order=invalid_order, held_review=review)
        self.assertEqual((outcome.state, outcome.reason, outcome.task),
                         (SerialSelectionState.HOLD, "reviewed-pass-outside-serial-prefix", None))

    def test_same_predecessor_subject_with_stale_version_does_not_count_as_closed(self):
        old = self.transition_fixture.active
        stale_next = previous.fictional_task_record("stale-next", predecessor=old)
        rows = (self.rows[0], SerialQueueCandidate(
            project_serial_task(stale_next, predecessor=old), 2, ReferenceQueueAuthority.AUTO,
        ))
        review = held_fixture_review(material_inputs=(stale_next,))
        out = self.select(rows, independently_held_order=rows, held_review=review)
        self.assertEqual((out.state, out.reason, out.task),
                         (SerialSelectionState.HOLD, "exact-predecessor-not-closed", None))

    def test_scope_human_gate_and_wrong_exact_task_do_not_select(self):
        owner = (self.rows[0], replace(self.rows[1], authority=ReferenceQueueAuthority.OWNER), self.rows[2])
        self.assertEqual(self.select(owner, independently_held_order=owner).reason,
                         "earliest-task-requires-separate-decision")
        foreign = OrganizationScope(Identity("organization", "fictional-other", "platform"))
        self.assertEqual(self.select(organization=foreign).reason, "task-outside-reference-scope")
        other_task = held_fixture_review(material_inputs=(previous.fictional_task_record("unrelated"),))
        self.assertEqual(self.select(held_review=other_task).reason, "missing-gate-for-exact-task")
        self.assertEqual(self.select(independently_held_policy=None).reason, "existing-policy-or-fixture-gate-not-matched")
        denied = held_fixture_review(material_inputs=(self.next_record,), deny=GovernedGateKind.AUTHORIZATION)
        self.assertEqual(self.select(held_review=denied).reason, "existing-policy-or-fixture-gate-not-matched")
