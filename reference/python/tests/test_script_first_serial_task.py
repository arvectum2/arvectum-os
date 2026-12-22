"""SF-051: one fictional task maps to existing canonical and execution pins."""
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
import unittest

from arvectum_os_ref.canonical_lineage import CanonicalLineage
from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.governed_execution import (
    GovernedExecutionLifecycle, GovernedExecutionLineage, admit_ready_execution,
    transition_governed_execution,
)
from arvectum_os_ref.serial_task_reference import (
    REFERENCE_TASK_SCHEMA, REFERENCE_TASK_SCOPE, REFERENCE_TASK_SEMANTIC,
    ReferenceTaskStatus, SerialTaskProjectionError, identity_token, project_serial_task,
    validate_serial_task_successor,
)
from test_script_first_fixture_selection import START, _id, fixture_contract, held_fixture_review


def fictional_task_record(name, *, revision="v1", status="OPEN", predecessor=None, prior=None, evidence=()):
    contract = fixture_contract()
    refs = (contract.record.accountable_owner_id,)
    payload = (("operation", contract.operations[0].operation_name), ("criterion.C01", "Exact fixture evidence"))
    if predecessor is not None:
        payload += (
            ("predecessor.subject", identity_token(predecessor.subject_id)),
            ("predecessor.version", identity_token(predecessor.version_id)),
        )
        refs += (predecessor.subject_id, predecessor.version_id)
    for i, item in enumerate(evidence, 1):
        payload += ((f"evidence.{i}", identity_token(item.version_id)),)
        refs += (item.subject_id, item.version_id)
    return replace(
        contract.record, subject_id=_id("fictional-task", name),
        version_id=_id("fictional-task-version", f"{name}-{revision}"),
        semantic_type=REFERENCE_TASK_SEMANTIC, schema_version=REFERENCE_TASK_SCHEMA,
        authority_scope=REFERENCE_TASK_SCOPE, lifecycle_status=status,
        predecessor_version_id=prior, payload=payload, provenance_refs=refs,
    )


class SerialTaskContractTests(unittest.TestCase):
    def setUp(self):
        self.evidence = fixture_contract().record
        self.predecessor = fictional_task_record("earlier", status="PASS")
        self.previous = fictional_task_record("current")
        self.task = fictional_task_record(
            "current", revision="v2", status="IN_PROGRESS", predecessor=self.predecessor,
            prior=self.previous.version_id, evidence=(self.evidence,),
        )
        self.execution = held_fixture_review(material_inputs=(self.task,)).execution

    def project(self, task=None, **kwargs):
        params = dict(predecessor=self.predecessor, evidence=(self.evidence,), execution=self.execution)
        params.update(kwargs)
        return project_serial_task(self.task if task is None else task, **params)

    def test_reuses_canonical_task_evidence_and_existing_execution_version(self):
        view = self.project()
        self.assertEqual(view.task, GovernedVersionPin.from_record(self.task))
        self.assertEqual(view.task.subject_id, self.previous.subject_id)
        self.assertEqual(view.prior_revision_id, self.previous.version_id)
        self.assertEqual(view.predecessor_task, GovernedVersionPin.from_record(self.predecessor))
        self.assertNotEqual(view.predecessor_task.version_id, view.prior_revision_id)
        self.assertEqual(view.criteria, (("C01", "Exact fixture evidence"),))
        self.assertEqual(view.status, ReferenceTaskStatus.IN_PROGRESS)
        self.assertEqual(view.evidence, (GovernedVersionPin.from_record(self.evidence),))
        self.assertEqual(view.execution, GovernedVersionPin.from_record(self.execution.record))
        self.assertFalse(hasattr(view, "can_proceed"))
        with self.assertRaises(FrozenInstanceError):
            view.status = ReferenceTaskStatus.PASS

    def test_root_without_execution_or_evidence_is_only_open_projection(self):
        view = project_serial_task(self.previous)
        self.assertEqual(view.status, ReferenceTaskStatus.OPEN)
        self.assertIsNone(view.execution)
        self.assertIsNone(view.predecessor_task)
        self.assertEqual(view.evidence, ())

    def test_missing_or_changed_predecessor_and_evidence_cannot_be_substituted(self):
        changed = replace(self.predecessor, version_id=_id("fictional-task-version", "earlier-other"))
        for args in (
            {"predecessor": None},
            {"predecessor": changed},
            {"evidence": ()},
            {"evidence": (self.evidence,) * 2},
        ):
            with self.subTest(args=tuple(args)):
                with self.assertRaises(SerialTaskProjectionError):
                    self.project(**args)

    def test_wrong_execution_version_or_payload_cannot_define_task(self):
        for task in (
            replace(self.task, version_id=_id("fictional-task-version", "current-unreviewed")),
            replace(self.task, payload=self.task.payload + (("unknown", "payload"),)),
            replace(self.task, lifecycle_status="foreign-status"),
        ):
            with self.subTest(status=task.lifecycle_status):
                with self.assertRaises(SerialTaskProjectionError):
                    self.project(task)

class SerialTaskTransitionTests(unittest.TestCase):
    def setUp(self):
        self.root = fictional_task_record("sequence")
        self.open_lineage = CanonicalLineage((self.root,))
        self.active = self.next_record(self.root, "active", "IN_PROGRESS", 1)
        self.history = self.verify(self.open_lineage, self.active)

    @staticmethod
    def next_record(before, suffix, status, seconds):
        return replace(before, version_id=_id("fictional-task-version", "sequence-" + suffix),
                       predecessor_version_id=before.version_id, lifecycle_status=status,
                       created_at=START + timedelta(seconds=seconds))

    @staticmethod
    def verify(history, proposed, **kwargs):
        args = dict(prior_lineage=history, independently_held_head=GovernedVersionPin.from_record(history.head),
                    proposed=proposed)
        args.update(kwargs)
        return validate_serial_task_successor(**args)

    def completed_execution(self, *, expire_gate=False):
        held, created = held_fixture_review(material_inputs=(self.active,), with_created=True)
        actor = held.request.access.actor
        decisions = held.decisions
        if expire_gate:
            gate = decisions[0]
            decisions = (replace(gate, record=replace(
                gate.record, effective_until=START + timedelta(seconds=5),
            )), *decisions[1:])
        ready = admit_ready_execution(
            held.execution, decisions=decisions, actor=actor,
            version_id=_id("execution-version", "closure-fixture-ready"), created_at=START + timedelta(seconds=3),
        )
        running = transition_governed_execution(
            ready, lifecycle=GovernedExecutionLifecycle.RUNNING, actor=actor,
            version_id=_id("execution-version", "closure-fixture-running"), created_at=START + timedelta(seconds=4),
        )
        succeeded = transition_governed_execution(
            running, lifecycle=GovernedExecutionLifecycle.SUCCEEDED, actor=actor,
            version_id=_id("execution-version", "closure-fixture-success"), created_at=START + timedelta(seconds=5),
        )
        return GovernedExecutionLineage((created, held.execution, ready, running, succeeded))

    def criterion_result(self, execution, *, criterion="C01", outcome="PASS"):
        return replace(
            self.active, semantic_type="example.script-first-criterion-result", schema_version="criterion-result/1",
            subject_id=_id("fictional-criterion", "sequence-result"),
            version_id=_id("fictional-criterion-version", "sequence-result-v1"), lifecycle_status=outcome,
            predecessor_version_id=None, created_at=START + timedelta(seconds=6),
            provenance_refs=(self.active.subject_id, self.active.version_id, execution.record.version_id),
            payload=(
                ("criterion", criterion), ("outcome", outcome),
                ("task.subject", identity_token(self.active.subject_id)),
                ("task.version", identity_token(self.active.version_id)),
                ("execution.version", identity_token(execution.record.version_id)),
            ),
        )

    def closed_record(self, execution, evidence):
        candidate = self.next_record(self.active, "closed", "PASS", 7)
        return replace(
            candidate, payload=candidate.payload + tuple(
                (f"evidence.{i}", identity_token(item.version_id)) for i, item in enumerate(evidence, 1)
            ),
            provenance_refs=candidate.provenance_refs + (execution.record.subject_id, execution.record.version_id)
            + tuple(ref for item in evidence for ref in (item.subject_id, item.version_id)),
        )

    def test_ready_blocked_resume_preserves_exact_criteria_and_head(self):
        blocked = self.next_record(self.active, "blocked", "BLOCKED", 2)
        blocked_history = self.verify(self.history, blocked)
        resumed = self.next_record(blocked, "resumed", "IN_PROGRESS", 3)
        self.assertEqual(self.verify(blocked_history, resumed).head, resumed)
        self.assertEqual(self.history.head, self.active)

    def test_unpermitted_transition_stale_head_or_criteria_change_is_rejected(self):
        for base, candidate, override in (
            (self.open_lineage, self.next_record(self.root, "skip", "PASS", 2), {}),
            (self.history, self.next_record(self.active, "na", "NOT_APPLICABLE", 2), {}),
            (self.history, self.next_record(self.active, "stale", "BLOCKED", 2),
             {"independently_held_head": GovernedVersionPin.from_record(self.root)}),
            (self.open_lineage, replace(self.active, payload=(("operation", self.active.payload[0][1]),
                                                             ("criterion.C01", "Different criterion"))), {}),
        ):
            with self.subTest(status=candidate.lifecycle_status):
                with self.assertRaises(SerialTaskProjectionError):
                    self.verify(base, candidate, **override)

    def test_pass_requires_complete_success_lineage_and_each_exact_criterion(self):
        execution = self.completed_execution()
        final = execution.head()
        evidence = (self.criterion_result(final),)
        candidate = self.closed_record(final, evidence)
        with self.assertRaisesRegex(SerialTaskProjectionError, "independently held"):
            self.verify(self.history, candidate, proposed_evidence=evidence, completed_execution=execution)
        closed = self.verify(self.history, candidate, proposed_evidence=evidence,
                             independently_held_evidence=evidence, completed_execution=execution)
        self.assertEqual(closed.head, candidate)

        for completed, records in (
            (None, evidence), (final, evidence), (execution, ()),
            (GovernedExecutionLineage((execution.versions[0],)), evidence),
            (self.completed_execution(expire_gate=True), evidence),
            (execution, (self.criterion_result(final, criterion="different"),)),
            (execution, (self.criterion_result(final, outcome="FAIL"),)),
        ):
            with self.subTest(fixture_records=len(records)):
                with self.assertRaises(SerialTaskProjectionError):
                    self.verify(self.history, self.closed_record(final, records),
                                proposed_evidence=records, independently_held_evidence=records, completed_execution=completed)
        with self.assertRaisesRegex(SerialTaskProjectionError, "not allowed"):
            self.verify(closed, self.next_record(candidate, "reopen", "IN_PROGRESS", 8),
                        prior_evidence=evidence, proposed_evidence=evidence)
