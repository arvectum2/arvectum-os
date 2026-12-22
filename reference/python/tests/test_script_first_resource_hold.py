"""SF-083: the existing held attempt can checkpoint a limit without substitution."""
from dataclasses import replace
from hashlib import sha256
import json
import unittest
from unittest.mock import Mock

from arvectum_os_ref.serial_task_checkpoint import (
    CheckpointNextAction, prepare_reference_checkpoint, verify_reference_checkpoint,
)
from arvectum_os_ref.serial_task_claim import reference_claim_bytes
from arvectum_os_ref.serial_task_reference import project_serial_task
import test_script_first_resource_policy as policy
from test_script_first_serial_task import fictional_task_record


def _fixture_on_bounded_resource(case, *, held_task, held_claim, run_software, request_draft):
    """Only a synthetic branch composition; callbacks in the test are not live ports."""
    choice = policy._reference_table(case)
    if choice in {"S0_REFERENCE", "S1_REFERENCE"}:
        return choice, run_software()
    if choice == "A1_REFERENCE_DRAFT":
        return choice, request_draft()
    if choice not in {"HOLD_SOFTWARE", "HOLD_INTELLECTUAL"}:
        return choice, None
    resource = case.software_resource if choice == "HOLD_SOFTWARE" else case.intellectual_resource
    blocker = {
        policy._Resource.LIMIT: "fictional resource bound reached",
        policy._Resource.UNKNOWN: "fictional resource availability unverified",
    }.get(resource, "fictional resource admission requires review")
    task = project_serial_task(held_task)
    packet = prepare_reference_checkpoint(
        view=task, independently_held_task=task.task,
        claim_marker=held_claim, independently_held_claim_sha=sha256(held_claim).hexdigest(),
        next_action=CheckpointNextAction.AWAIT_REVIEW, blocker=blocker,
    )
    return choice, packet


class ReferenceResourceHoldTests(unittest.TestCase):
    def setUp(self):
        self.task = fictional_task_record("fictional-resource-held", status="IN_PROGRESS")
        self.task_view = project_serial_task(self.task)
        self.marker = reference_claim_bytes(self.task_view.task)
        self.software = Mock(return_value="fictional-software-done")
        self.draft = Mock(return_value="fictional-draft-only")
        fixture = policy.ReferenceResourcePolicyMappingTests()
        fixture.setUp()
        self.eligible, self.prospective_draft = fixture.software, fixture.draft

    def run_fixture(self, case):
        return _fixture_on_bounded_resource(
            case, held_task=self.task, held_claim=self.marker, run_software=self.software, request_draft=self.draft,
        )

    def test_exhausted_or_unknown_resource_retains_exact_checkpoint_and_calls_no_alternative(self):
        possible_intellectual = replace(
            self.prospective_draft, software=policy._Software.EXACT_QUALITY,
            software_resource=policy._Resource.LIMIT,
        )
        for case, status, why in (
            (possible_intellectual, "HOLD_SOFTWARE", "fictional resource bound reached"),
            (replace(self.prospective_draft, intellectual_resource=policy._Resource.LIMIT),
             "HOLD_INTELLECTUAL", "fictional resource bound reached"),
            (replace(self.prospective_draft, intellectual_resource=policy._Resource.UNKNOWN),
             "HOLD_INTELLECTUAL", "fictional resource availability unverified"),
        ):
            with self.subTest(status=status, blocker=why):
                actual, packet = self.run_fixture(case)
                self.assertEqual(actual, status)
                verified = verify_reference_checkpoint(
                    packet.body, independently_held_reference=packet.reference, view=self.task_view,
                    claim_marker=self.marker, independently_held_claim_sha=sha256(self.marker).hexdigest(),
                )
                payload = json.loads(verified.body)
                self.assertEqual((payload["next_action"], payload["blocker"], payload["status"]),
                                 ("AWAIT_REVIEW", why, "IN_PROGRESS"))
                self.assertEqual(verified.reference.task, self.task_view.task)
                self.assertEqual(reference_claim_bytes(self.task_view.task), self.marker)
        self.software.assert_not_called()
        self.draft.assert_not_called()

    def test_unchanged_admitted_deterministic_fixture_is_a_distinct_positive_control(self):
        self.assertEqual(self.run_fixture(self.eligible), ("S1_REFERENCE", "fictional-software-done"))
        self.software.assert_called_once_with()
        self.draft.assert_not_called()
