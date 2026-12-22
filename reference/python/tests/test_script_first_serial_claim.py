"""SF-054 native exclusivity against two local fictional contenders."""
from dataclasses import replace
import os
from pathlib import Path
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.serial_task_claim import (
    CLAIM_NAME, HeldReferenceClaimScope, ReferenceClaimState, claim_reference_task,
)
from arvectum_os_ref.serial_task_selection import SerialSelection, SerialSelectionState
from test_script_first_serial_task import fictional_task_record


def _inputs(root, name):
    task = fictional_task_record(name)
    pin = GovernedVersionPin.from_record(task)
    info = root.stat()
    return SerialSelection(SerialSelectionState.NEXT, "fictional", pin), HeldReferenceClaimScope(
        root=root, device=info.st_dev, inode=info.st_ino, organization=task.organization, selected_task=pin,
    )


def _worker(root, task):
    selection, held = _inputs(Path(root), task)
    print("READY", flush=True)
    if sys.stdin.readline() != "GO\n":
        raise SystemExit(2)
    print(claim_reference_task(selection, held=held).state.value, flush=True)


class SerialClaimFixtureTests(unittest.TestCase):
    def setUp(self):
        self.scratch = TemporaryDirectory(prefix="script-first-claim-fixture.")
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name).resolve()
        self.marker = self.root / CLAIM_NAME

    def test_exact_duplicate_and_other_task_never_claim_twice(self):
        original = _inputs(self.root, "one")
        wrong_directory_pin = replace(original[1], inode=original[1].inode + 1)
        unreviewed = claim_reference_task(original[0], held=None)
        wrong_scope = claim_reference_task(original[0], held=wrong_directory_pin)
        self.assertEqual((unreviewed.state, wrong_scope.state), (ReferenceClaimState.HOLD,) * 2)
        self.assertFalse(self.marker.exists())
        first = claim_reference_task(original[0], held=original[1])
        self.assertEqual(first.state, ReferenceClaimState.CLAIMED)
        previous = self.marker.read_bytes()
        for selection, held in (original, _inputs(self.root, "two")):
            self.assertEqual(claim_reference_task(selection, held=held).state, ReferenceClaimState.BUSY)
        self.assertEqual(self.marker.read_bytes(), previous)
        self.assertEqual(self.marker.stat().st_mode & 0o777, 0o600)

    def test_directory_alias_or_same_name_without_exact_selection_holds(self):
        selection, held = _inputs(self.root, "one")
        alias = self.root / "script-first-claim-fixture.alias"
        alias.symlink_to(self.root, target_is_directory=True)
        result = claim_reference_task(selection, held=replace(held, root=alias))
        self.assertEqual(result.state, ReferenceClaimState.HOLD)
        wrong = _inputs(self.root, "two")[0]
        self.assertEqual(claim_reference_task(wrong, held=held).state, ReferenceClaimState.HOLD)
        self.assertFalse(self.marker.exists())

    def test_existing_foreign_link_and_partial_write_remain_untouched(self):
        target = self.root / "synthetic-foreign"
        target.write_bytes(b"do not touch")
        self.marker.symlink_to(target)
        selection, held = _inputs(self.root, "one")
        self.assertEqual(claim_reference_task(selection, held=held).state, ReferenceClaimState.BUSY)
        self.assertTrue(self.marker.is_symlink())
        self.assertEqual(target.read_bytes(), b"do not touch")
        self.marker.unlink()  # only the link this test created to exercise the next fixture case
        write = os.write
        with patch("arvectum_os_ref.serial_task_claim.os.write", side_effect=lambda fd, raw: write(fd, raw[:3])):
            self.assertEqual(claim_reference_task(selection, held=held).state, ReferenceClaimState.HOLD)
        self.assertEqual(self.marker.stat().st_size, 3)
        self.assertEqual(claim_reference_task(selection, held=held).state, ReferenceClaimState.BUSY)

    def test_two_ready_processes_contend_for_one_feature_marker(self):
        worker = (
            "import sys;"
            "sys.path.insert(0,'tests');"
            "from test_script_first_serial_claim import _worker;"
            "_worker(sys.argv[1],sys.argv[2])"
        )
        workers = []
        try:
            for task in ("race-a", "race-b"):
                flags = ["-O"] if sys.flags.optimize else []
                workers.append(subprocess.Popen(
                    [sys.executable, "-B", "-E", "-s", *flags, "-c", worker, str(self.root), task],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                ))
            for process in workers:
                readable, _, _ = select.select([process.stdout], [], [], 8)
                self.assertTrue(readable, "fixture contender did not reach native barrier")
                self.assertEqual(process.stdout.readline(), "READY\n")
            for process in workers:
                process.stdin.write("GO\n")
                process.stdin.flush()
            outcomes = []
            for process in workers:
                stdout, stderr = process.communicate(timeout=8)
                self.assertEqual((process.returncode, stderr), (0, ""))
                outcomes.append(stdout.strip())
            self.assertCountEqual(outcomes, ["CLAIMED", "BUSY"])
            self.assertEqual(tuple(self.root.iterdir()), (self.marker,))
            selection, held = _inputs(self.root, "race-after")
            self.assertEqual(claim_reference_task(selection, held=held).state, ReferenceClaimState.BUSY)
        finally:
            for process in workers:
                if process.poll() is None:
                    process.kill()
                    process.communicate(timeout=3)
