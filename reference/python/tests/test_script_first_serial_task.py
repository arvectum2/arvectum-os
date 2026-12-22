"""SF-051: one fictional task maps to existing canonical and execution pins."""
from dataclasses import FrozenInstanceError, replace
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.serial_task_reference import (
    REFERENCE_TASK_SCHEMA, REFERENCE_TASK_SCOPE, REFERENCE_TASK_SEMANTIC,
    ReferenceTaskStatus, SerialTaskProjectionError, identity_token, project_serial_task,
)
from test_script_first_fixture_selection import _id, fixture_contract, held_fixture_review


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
