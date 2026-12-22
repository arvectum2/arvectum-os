"""SF-061 reference evidence has exact version bindings, not approval."""
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
import unittest

from arvectum_os_ref.event_provenance import ReconstructionManifest
from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.reference_closure_evidence import (
    ClosureEvidenceError, ReferenceEvidenceKind, project_reference_closure_evidence,
)
from arvectum_os_ref.serial_task_reference import identity_token
from test_script_first_fixture_selection import START, _id, fixture_contract, held_fixture_review


def fictional_closure_evidence():
    record = fixture_contract().record
    source = replace(record, subject_id=_id("source-subject", "fictional-reference-source"),
                     version_id=_id("source-version", "fictional-reference-source-v1"),
                     semantic_type="example.script-first-source-revision",
                     authority_scope="reference-fixture/closure-evidence", schema_version="reference-closure-evidence/1",
                     lifecycle_status="Retained", payload=(("commit", "1" * 40), ("tree", "2" * 40)))
    held = held_fixture_review(material_inputs=(source,))
    work = held.execution

    def fact(kind, name, outcome, artifact_sha=None, actor=held.request.access.actor):
        fields = (
            ("kind", kind), ("name", name), ("source_version", identity_token(source.version_id)),
            ("execution_version", identity_token(work.execution_version_id)),
        )
        if artifact_sha is not None:
            fields += (("sha256", artifact_sha),)
        return replace(
            source, subject_id=_id("fact", name), version_id=_id("fact-version", name + "-v1"),
            semantic_type="example.script-first-evidence-fact", lifecycle_status=outcome, payload=fields,
            creation_actor=actor, accountable_owner_id=actor.actual_principal.principal_id,
            provenance_refs=(source.version_id, work.execution_version_id), created_at=START + timedelta(seconds=4),
        )

    artifact = fact("artifact", "synthetic-output", "RECORDED", "3" * 64)
    test = fact("test", "synthetic-suite", "PASS")
    review = fact("review", "synthetic-independent-review", "PENDING", actor=held.decisions[0].record.creation_actor)
    event = GovernedVersionPin(_id("event", "fictional-observation"), _id("event-version", "fictional-v1"),
                                "example.event", "fictional/reference", "Retained")
    manifest = ReconstructionManifest(
        organization=work.organization, execution_subject_id=work.execution_subject_id,
        initiating_actor_id=held.request.access.actor.actual_principal.principal_id,
        operation_name=work.operation_name, workflow=work.workflow,
        material_inputs=work.material_inputs, gate_decisions=(),
        execution_versions=(GovernedVersionPin.from_record(work.record),),
        results=(GovernedVersionPin.from_record(artifact),), events=(event,),
        event_types=(("example.event", "1"),), correlation_refs=(work.execution_subject_id,),
        causation_refs=(work.execution_version_id,), provenance_refs=(source.version_id, work.execution_version_id),
        product_contract=work.product_contract,
    )
    return source, work, manifest, (artifact, test, review)


class ReferenceClosureEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.source, self.work, self.manifest, self.facts = fictional_closure_evidence()

    def project(self, **overrides):
        data = dict(source_revision=self.source, execution=self.work, manifest=self.manifest, facts=self.facts)
        data.update(overrides)
        return project_reference_closure_evidence(**data)

    def test_exact_candidate_execution_artifact_tests_and_review_are_attributable(self):
        view = self.project()
        self.assertEqual(view.schema_version, 1)
        self.assertEqual((view.candidate_commit, view.candidate_tree), ("1" * 40, "2" * 40))
        self.assertEqual(view.execution, GovernedVersionPin.from_record(self.work.record))
        self.assertEqual(view.material_inputs, self.work.material_inputs)
        artifact, test, review = view.entries
        self.assertEqual((artifact.kind, artifact.sha256), (ReferenceEvidenceKind.ARTIFACT, "3" * 64))
        self.assertEqual((test.outcome, review.outcome), ("PASS", "PENDING"))
        self.assertNotEqual(test.actor, review.actor)
        self.assertFalse(hasattr(view, "approval") or hasattr(view, "can_close"))
        with self.assertRaises(FrozenInstanceError):
            view.candidate_tree = "changed"

    def test_wrong_source_execution_or_artifact_version_rejected(self):
        artifact, test, review = self.facts
        other_pin = replace(self.manifest.execution_versions[0], version_id=_id("execution-version", "old-execution"))
        artifact_alias = replace(artifact, version_id=_id("fact-version", "different-output"))
        bad_test = replace(test, payload=tuple(
            (k, "not-the-pinned-execution" if k == "execution_version" else v)
            for k, v in test.payload
        ))
        for args in (
            {"source_revision": replace(self.source, version_id=_id("source-version", "different"))},
            {"manifest": replace(self.manifest, execution_versions=(other_pin,))},
            {"facts": (artifact_alias, test, review)},
            {"facts": (artifact, bad_test, review)},
            {"facts": (artifact, test, test, review)},
        ):
            with self.subTest(keys=tuple(args)):
                with self.assertRaises(ClosureEvidenceError):
                    self.project(**args)

    def test_failed_test_and_denied_review_are_preserved_not_promoted(self):
        artifact, test, review = self.facts
        view = self.project(facts=(artifact, replace(test, lifecycle_status="FAIL"),
                                  replace(review, lifecycle_status="DENY")))
        self.assertEqual(tuple(entry.outcome for entry in view.entries), ("RECORDED", "FAIL", "DENY"))
        self.assertEqual(len(self.project(facts=()).entries), 0)
