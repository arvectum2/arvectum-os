"""SF-055: checked immutable checkpoint packet and exact prior-state linkage."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.serial_task_checkpoint import (
    CheckpointNextAction, CheckpointValidationError,
    prepare_reference_checkpoint, verify_reference_checkpoint,
)
from arvectum_os_ref.serial_task_claim import (
    CLAIM_NAME, HeldReferenceClaimScope, ReferenceClaimState, claim_reference_task,
)
from arvectum_os_ref.serial_task_reference import ReferenceTaskStatus, project_serial_task
from arvectum_os_ref.serial_task_selection import SerialSelection, SerialSelectionState
from test_script_first_fixture_selection import fixture_contract
from test_script_first_serial_task import fictional_task_record


class SerialCheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="script-first-claim-fixture.")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        task = fictional_task_record("checkpoint", evidence=(fixture_contract().record,))
        self.view = project_serial_task(task, evidence=(fixture_contract().record,))
        self.pin = GovernedVersionPin.from_record(task)
        directory = self.root.stat()
        outcome = claim_reference_task(
            SerialSelection(SerialSelectionState.NEXT, "fictional-test", self.pin),
            held=HeldReferenceClaimScope(root=self.root, device=directory.st_dev, inode=directory.st_ino,
                                         organization=task.organization, selected_task=self.pin),
        )
        self.assertEqual(outcome.state, ReferenceClaimState.CLAIMED)
        self.marker = (self.root / CLAIM_NAME).read_bytes()
        self.claim_sha = outcome.marker_sha256

    def prepare(self, **overrides):
        args = dict(view=self.view, independently_held_task=self.pin, claim_marker=self.marker,
                    independently_held_claim_sha=self.claim_sha, next_action=CheckpointNextAction.VERIFY_EVIDENCE,
                    blocker=None)
        args.update(overrides)
        return prepare_reference_checkpoint(**args)

    def verify(self, raw, reference, **overrides):
        args = dict(view=self.view, independently_held_reference=reference, claim_marker=self.marker,
                    independently_held_claim_sha=self.claim_sha)
        args.update(overrides)
        return verify_reference_checkpoint(raw, **args)

    def test_checkpoint_preserves_exact_state_evidence_and_next_action(self):
        packet = self.prepare()
        body = json.loads(packet.body)
        self.assertEqual((body["status"], body["generation"], body["next_action"]), ("OPEN", 1, "VERIFY_EVIDENCE"))
        self.assertEqual(body["operation"], self.view.operation_name)
        self.assertIsNone(body["execution"])
        self.assertEqual(len(body["evidence"]), 1)
        self.assertIsNone(body["blocker"])
        self.assertEqual(self.verify(packet.body, packet.reference), packet)

    def test_retry_blocker_chains_prior_exact_receipt_without_overwriting(self):
        old = self.prepare()
        archive = self.root / "prior-fictional-checkpoint.json"
        archive.write_bytes(old.body)  # test harness only; component itself has no writer
        current = self.prepare(independently_held_prior=old.reference,
                               next_action=CheckpointNextAction.AWAIT_REVIEW, blocker="fixture transport unknown")
        self.assertEqual(self.verify(current.body, current.reference, independently_held_prior=old.reference), current)
        body = json.loads(current.body)
        self.assertEqual((body["generation"], body["prior_sha256"], body["blocker"]),
                         (2, old.reference.sha256, "fixture transport unknown"))
        self.assertEqual(archive.read_bytes(), old.body)
        self.assertEqual((self.root / CLAIM_NAME).read_bytes(), self.marker)
        with self.assertRaises(CheckpointValidationError):
            self.verify(current.body, current.reference,
                        independently_held_prior=replace(old.reference, sha256="a" * 64))

    def test_tampered_raw_prior_schema_or_claim_are_never_equivalent(self):
        original = self.prepare()
        payload = json.loads(original.body)
        payload["status"] = "PASS"
        tampered = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
        with self.assertRaises(CheckpointValidationError):
            self.verify(tampered, original.reference)
        with self.assertRaises(CheckpointValidationError):
            self.verify(tampered, replace(original.reference, sha256=sha256(tampered).hexdigest()))
        with self.assertRaises(CheckpointValidationError):
            self.verify(original.body, replace(original.reference, generation=True))
        with self.assertRaises(CheckpointValidationError):
            self.verify(original.body, original.reference, view=replace(self.view, operation_name="other"))
        with self.assertRaises(CheckpointValidationError):
            self.prepare(claim_marker=b"unrelated", independently_held_claim_sha=sha256(b"unrelated").hexdigest())

    def test_same_exact_task_pin_cannot_claim_a_different_nonterminal_status(self):
        altered = replace(self.view, status=ReferenceTaskStatus.IN_PROGRESS)
        self.assertEqual(altered.task, self.pin)
        with self.assertRaises(CheckpointValidationError):
            self.prepare(view=altered)
        ready = self.prepare()
        with self.assertRaises(CheckpointValidationError):
            self.verify(ready.body, ready.reference, view=altered)

    def test_missing_blocker_or_premature_terminal_status_holds(self):
        with self.assertRaises(CheckpointValidationError):
            self.prepare(next_action=CheckpointNextAction.AWAIT_REVIEW)
        with self.assertRaises(CheckpointValidationError):
            self.prepare(view=replace(self.view, status=ReferenceTaskStatus.BLOCKED))
        with self.assertRaises(CheckpointValidationError):
            self.prepare(view=replace(self.view, status=ReferenceTaskStatus.PASS))
