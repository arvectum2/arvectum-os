"""Validate one new versioned fixture view without changing the WSF-05 route."""
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
import json
import unittest

from arvectum_os_ref.executor_policy_reference import ExecutorFixtureScope, ExecutorPolicySource, project_executor_policy_v2
from arvectum_os_ref.reference_workspace_task_view import (
    HeldWorkspaceTaskSource, ReferenceWorkspaceTaskError, TASK_VIEW_SCHEMA, project_workspace_reference_task,
)
from arvectum_os_ref.serial_task_checkpoint import CheckpointNextAction, prepare_reference_checkpoint
from arvectum_os_ref.serial_task_claim import reference_claim_bytes
from arvectum_os_ref.serial_task_reference import project_serial_task
from test_script_first_executor_policy import policy_source_fixture
from test_script_first_fixture_selection import START, fixture_contract, held_fixture_review
from test_script_first_serial_task import fictional_task_record


class WorkspaceReferenceTaskViewTests(unittest.TestCase):
    def setUp(self):
        secret_like_fixture = replace(fixture_contract().record, payload=(("body", "FICTITIOUS_EVIDENCE_CONTENT"),))
        self.evidence = (secret_like_fixture,)
        self.task = fictional_task_record("fixture-workspace-view", status="IN_PROGRESS", evidence=self.evidence)
        self.execution = held_fixture_review(material_inputs=(self.task,)).execution
        view = project_serial_task(self.task, evidence=self.evidence, execution=self.execution)
        self.policy = project_executor_policy_v2(
            policy_source_fixture(), source=ExecutorPolicySource(revision="1" * 40, sha256="2" * 64),
            scope=ExecutorFixtureScope(organization=self.task.organization, operation_name=view.operation_name),
        )
        self.marker = reference_claim_bytes(view.task)
        self.claim_sha256 = sha256(self.marker).hexdigest()
        self.checkpoint = prepare_reference_checkpoint(
            view=view, independently_held_task=view.task, claim_marker=self.marker,
            independently_held_claim_sha=self.claim_sha256,
            next_action=CheckpointNextAction.AWAIT_REVIEW, blocker="FICTITIOUS_INTERNAL_BLOCKER_TEXT",
        )
        self.held = HeldWorkspaceTaskSource(
            self.task, self.policy, self.checkpoint.reference, self.claim_sha256, START + timedelta(seconds=8),
            execution=self.execution, evidence=self.evidence,
        )

    def project(self, **overrides):
        args = dict(task=self.task, policy=self.policy, execution=self.execution, evidence=self.evidence,
                    raw_checkpoint=self.checkpoint.body, claim_marker=self.marker, held=self.held)
        args.update(overrides)
        return project_workspace_reference_task(**args)

    def test_versioned_allowed_shape_exact_current_status_and_explicit_no_authority(self):
        raw = self.project()
        packet = json.loads(raw)
        self.assertEqual(raw, self.project())
        self.assertEqual(set(packet), {"schema", "derived", "canonical_authority",
                                      "organizational_authority_provided", "execution_authorized", "source_state",
                                      "source_as_of", "task", "execution", "checkpoint", "policy", "evidence"})
        self.assertEqual(packet["schema"], TASK_VIEW_SCHEMA)
        self.assertNotEqual(packet["schema"], "arvectum.workspace.owner-project-queue/1")
        self.assertTrue(packet["derived"])
        self.assertEqual((packet["canonical_authority"], packet["organizational_authority_provided"],
                          packet["execution_authorized"]), (False, False, False))
        self.assertEqual(packet["task"]["status"], "IN_PROGRESS")
        self.assertEqual(packet["execution"]["version"][1], self.execution.execution_version_id.value)
        self.assertEqual(packet["checkpoint"], {"generation": 1, "sha256": self.checkpoint.reference.sha256,
                                                "next_action": "AWAIT_REVIEW"})
        self.assertEqual(packet["policy"], {"revision": self.policy.source.revision, "sha256": self.policy.source.sha256})
        self.assertEqual(len(packet["evidence"]), 1)
        self.assertNotIn(b"FICTITIOUS_", raw)

    def test_changed_checkpoint_missing_evidence_and_wrong_source_scope_do_not_project(self):
        corrupt = self.checkpoint.body.replace(b"AWAIT_REVIEW", b"VERIFY_EVIDENCE")
        wrong_policy = replace(self.policy, scope=replace(self.policy.scope, operation_name="another-fiction"))
        for overrides in (
            {"raw_checkpoint": corrupt}, {"evidence": ()},
            {"policy": wrong_policy, "held": replace(self.held, policy=wrong_policy)},
            {"execution": None}, {"claim_marker": b"unverified"},
            {"held": replace(self.held, as_of=START.replace(tzinfo=None))},
            {"held": replace(self.held, as_of=START)},
        ):
            with self.subTest(keys=tuple(overrides)):
                with self.assertRaises(ReferenceWorkspaceTaskError):
                    self.project(**overrides)
