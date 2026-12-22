"""SF-115: readback failures and same-event replay boundary in a stock OS fixture."""
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from arvectum_os_ref.serial_task_checkpoint import CheckpointNextAction, prepare_reference_checkpoint
from arvectum_os_ref.serial_task_claim import CLAIM_NAME, ReferenceClaimState, claim_reference_task
from arvectum_os_ref.serial_task_reference import project_serial_task
from arvectum_os_ref.serial_task_selection import SerialSelection, SerialSelectionState
import test_script_first_serial_restart as native
from test_script_first_awm_pilot_baseline import observe_local_pilot_baseline, pilot_fixture_inputs


class _FixtureInputUnavailable(RuntimeError):
    """Injected source read failure, not a claim about a real source."""


class _FixtureReadbackUncertain(RuntimeError):
    """Injected loss of a fixture result after the attempt was reserved."""


def _attempt_fixture(root, *, read_event, operation):
    """One exact event for the held stock task only; not a runtime event queue."""
    task, scope = native._scope(root)
    manifest, _, receipt_sha = pilot_fixture_inputs()
    expected_event, = manifest.events
    try:
        event = read_event()
    except _FixtureInputUnavailable:
        return "HOLD_SOURCE", None
    if event != expected_event:
        return "HOLD_SOURCE", None
    claim = claim_reference_task(
        SerialSelection(SerialSelectionState.NEXT, "fictional-one-event-readback", scope.selected_task), held=scope,
    )
    if claim.state is not ReferenceClaimState.CLAIMED:
        return claim.state.value, None
    try:
        result = operation()
        if result.stock_readbacks != 1:
            raise _FixtureReadbackUncertain()
        outcome, blocker = "REFERENCE_REVIEW_PENDING", "fictional readback retained for review"
    except _FixtureReadbackUncertain:
        outcome, blocker = "HOLD_OPERATION_UNKNOWN", "fictional outcome unavailable; keep original reservation"
    packet = prepare_reference_checkpoint(
        view=project_serial_task(task), independently_held_task=scope.selected_task,
        claim_marker=native._read(root, CLAIM_NAME, 4096), independently_held_claim_sha=claim.marker_sha256,
        next_action=CheckpointNextAction.AWAIT_REVIEW, blocker=blocker + '; receipt=' + receipt_sha,
    )
    fd = os.open(root / native._CHECKPOINT, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        if os.write(fd, packet.body) != len(packet.body):
            raise RuntimeError("partial synthetic checkpoint")
        os.fsync(fd)
    finally:
        os.close(fd)
    return outcome, {"pid": os.getpid(), "generation": packet.reference.generation,
                     "packet_sha": packet.reference.sha256, "claim_sha": claim.marker_sha256}


class LocalPilotRecoveryTests(unittest.TestCase):
    def setUp(self):
        manifest, _, _ = pilot_fixture_inputs()
        self.event, = manifest.events

    def test_failed_or_missing_source_never_reserves_or_executes(self):
        forbidden = Mock(side_effect=AssertionError("fixture cannot execute without exact held event"))
        with TemporaryDirectory(prefix="script-first-claim-fixture.") as home:
            root = Path(home).resolve()
            for read in (Mock(side_effect=_FixtureInputUnavailable), lambda: None,
                         lambda: self.event.subject_id):
                self.assertEqual(_attempt_fixture(root, read_event=read, operation=forbidden),
                                 ("HOLD_SOURCE", None))
                self.assertEqual(tuple(root.iterdir()), ())
        forbidden.assert_not_called()

    def test_uncertain_operation_is_not_retried_and_fresh_process_keeps_review_hold(self):
        with TemporaryDirectory(prefix="script-first-claim-fixture.") as home:
            root = Path(home).resolve()
            operation = Mock(side_effect=_FixtureReadbackUncertain)
            status, held = _attempt_fixture(root, read_event=lambda: self.event, operation=operation)
            self.assertEqual(status, "HOLD_OPERATION_UNKNOWN")
            self.assertIsNotNone(held)
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            self.assertEqual(sha256(before[native._CHECKPOINT]).hexdigest(), held["packet_sha"])
            rc, resumed = native.SerialFreshProcessRestartTests.run_native("resume", root, "budget", held=held)
            self.assertEqual((rc, resumed["status"], resumed["next_action"]),
                             (0, "VERIFIED_RECORD_ONLY", "AWAIT_REVIEW"))
            self.assertNotEqual(resumed["pid"], held["pid"])
            self.assertTrue(resumed["blocker"].endswith("; receipt=" + pilot_fixture_inputs()[2]))
            self.assertEqual(_attempt_fixture(root, read_event=lambda: self.event, operation=operation),
                             ("BUSY", None))
            self.assertEqual({p.name: p.read_bytes() for p in root.iterdir()}, before)
            operation.assert_called_once_with()

    def test_same_event_cannot_run_twice_even_after_successful_fixture_readback(self):
        with TemporaryDirectory(prefix="script-first-claim-fixture.") as home:
            root = Path(home).resolve()
            actual = Mock(wraps=observe_local_pilot_baseline)
            status, held = _attempt_fixture(root, read_event=lambda: self.event, operation=actual)
            self.assertEqual(status, "REFERENCE_REVIEW_PENDING")
            self.assertIsNotNone(held)
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            for _ in range(2):
                self.assertEqual(_attempt_fixture(root, read_event=lambda: self.event, operation=actual),
                                 ("BUSY", None))
            self.assertEqual({p.name: p.read_bytes() for p in root.iterdir()}, before)
            actual.assert_called_once_with()
