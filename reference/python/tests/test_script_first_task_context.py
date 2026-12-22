"""SF-071 uses stock task/execution pins without carrying uncited material."""
from dataclasses import FrozenInstanceError, replace
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.reference_task_context import (
    HeldReferenceContext, ReferenceContextCitation, ReferenceContextError, ReferenceContextSourceKind,
    project_reference_task_context,
)
from test_script_first_fixture_selection import _id, fixture_contract, held_fixture_review
from test_script_first_serial_task import fictional_task_record


class ReferenceTaskContextTests(unittest.TestCase):
    def setUp(self):
        self.predecessor = fictional_task_record("context-predecessor", status="PASS")
        root = fictional_task_record("context-current")
        self.task = fictional_task_record("context-current", revision="v2", status="IN_PROGRESS",
                                         predecessor=self.predecessor, prior=root.version_id)
        self.product = fixture_contract()
        exemplar = self.product.record
        self.knowledge = replace(exemplar, subject_id=_id("fictional-knowledge", "context-scope"),
                                 version_id=_id("fictional-knowledge-version", "context-scope-v1"),
                                 semantic_type="example.knowledge", lifecycle_status="Validated",
                                 payload=(("body", "fictional cited text is not projected"),))
        self.unused = replace(exemplar, subject_id=_id("fictional-knowledge", "unneeded"),
                              version_id=_id("fictional-knowledge-version", "unneeded-v1"),
                              semantic_type="example.unneeded",
                              payload=(("body", "fictional irrelevant material is not projected"),))
        self.execution = held_fixture_review(material_inputs=(self.task, self.knowledge, self.unused)).execution
        self.citations = (
            ReferenceContextCitation("R08", ReferenceContextSourceKind.PRODUCT_CONTRACT,
                                     self.product.version_pin, "reconstruction.scope"),
            ReferenceContextCitation("AC05", ReferenceContextSourceKind.KNOWLEDGE,
                                     GovernedVersionPin.from_record(self.knowledge), "resume.section-2"),
        )
        self.held = HeldReferenceContext(self.task, self.execution, ("R08", "AC05"), self.citations)

    def project(self, **overrides):
        inputs = dict(task=self.task, execution=self.execution, held=self.held, citations=self.citations,
                      predecessor=self.predecessor)
        inputs.update(overrides)
        return project_reference_task_context(**inputs)

    def test_bounded_context_reuses_current_task_pins_and_only_cited_clauses(self):
        view = self.project()
        self.assertEqual(view.schema_version, 1)
        self.assertEqual(view.task, GovernedVersionPin.from_record(self.task))
        self.assertEqual(view.execution, GovernedVersionPin.from_record(self.execution.record))
        self.assertEqual(view.workflow, self.execution.workflow)
        self.assertEqual(view.predecessor, GovernedVersionPin.from_record(self.predecessor))
        self.assertEqual(view.prior_revision, self.task.predecessor_version_id)
        self.assertEqual(view.required_gates, self.execution.required_gates)
        self.assertEqual(view.effects, self.execution.operation_side_effects)
        self.assertEqual(view.citations, self.citations)
        self.assertEqual(view.requirements, ("R08", "AC05"))
        self.assertNotIn(self.unused.version_id.value, repr(view))
        self.assertNotIn("fictional cited text", repr(view))
        self.assertFalse(hasattr(view, "authority") or hasattr(view, "may_execute"))
        with self.assertRaises(FrozenInstanceError):
            view.status = "PASS"

    def test_exact_task_execution_and_predecessor_are_required(self):
        changed = replace(self.task, payload=tuple(
            (key, "Unheld edit" if key == "criterion.C01" else value) for key, value in self.task.payload
        ))
        other_attempt = held_fixture_review().execution
        for args in ({"task": changed}, {"execution": other_attempt}, {"predecessor": None}):
            with self.subTest(args=tuple(args)):
                with self.assertRaises(ReferenceContextError):
                    self.project(**args)

    def test_uncovered_ambiguous_and_nonmaterial_citations_fail_closed(self):
        original, another = self.citations
        wrong_version = replace(original, source=replace(original.source, version_id=_id("version", "uncited")))
        raw_path = replace(original, clause="/tmp/fictional")
        task_alias = replace(original, source=GovernedVersionPin.from_record(self.task))
        contradicted = replace(original, kind=ReferenceContextSourceKind.RFC, clause="different")
        for citations in ((original,), (*self.citations, original), (wrong_version, another),
                          (raw_path, another), (task_alias, another), (*self.citations, contradicted)):
            with self.subTest(count=len(citations)):
                with self.assertRaises(ReferenceContextError):
                    self.project(citations=citations, held=replace(self.held, citations=citations))
        with self.assertRaises(ReferenceContextError):
            self.project(citations=(another, original))
