"""SF-042: v2 policy projection stays descriptive and fails closed."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from datetime import date
import unittest

from arvectum_os_ref.executor_policy_reference import (
    ExecutorFixtureScope, ExecutorPolicyProjectionError, ExecutorPolicySource,
    project_executor_policy_v2,
)
from arvectum_os_ref.identity import Identity
from arvectum_os_ref.security import OrganizationScope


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
