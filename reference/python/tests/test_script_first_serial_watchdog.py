"""SF-057: classify reviewed observations without taking recovery actions."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import unittest

from arvectum_os_ref.serial_task_checkpoint import CheckpointNextAction, prepare_reference_checkpoint
from arvectum_os_ref.serial_task_claim import reference_claim_bytes
from arvectum_os_ref.serial_task_reference import project_serial_task
from arvectum_os_ref.serial_task_watchdog import WatchdogSignal, observe_reference_watchdog
from test_script_first_serial_task import fictional_task_record


# Exact value from the tracked v1 watchdog declaration, not a new SLA or activation.
THRESHOLD = timedelta(minutes=90)
OBS_NOW = datetime(2026, 1, 1, 3, tzinfo=timezone.utc)


class SerialReferenceWatchdogTests(unittest.TestCase):
    def setUp(self):
        self.view = project_serial_task(fictional_task_record("watchdog-observations"))
        self.marker = reference_claim_bytes(self.view.task)
        self.claim_sha = sha256(self.marker).hexdigest()
        self.packet = prepare_reference_checkpoint(
            view=self.view, independently_held_task=self.view.task, claim_marker=self.marker,
            independently_held_claim_sha=self.claim_sha, next_action=CheckpointNextAction.VERIFY_EVIDENCE, blocker=None,
        )

    def observe(self, **overrides):
        args = dict(
            view=self.view, checkpoint_bytes=self.packet.body, separately_held_checkpoint=self.packet.reference,
            claim_marker=self.marker, separately_held_claim_sha=self.claim_sha, now=OBS_NOW,
            checkpoint_recorded_at=OBS_NOW - timedelta(seconds=5),
            material_progress_observed_at=OBS_NOW - timedelta(seconds=9), stale_after=THRESHOLD,
        )
        args.update(overrides)
        return observe_reference_watchdog(**args)

    def test_current_observations_are_not_execution_permission(self):
        self.assertEqual(self.observe(), (WatchdogSignal.OBSERVATIONS_CURRENT,))

    def test_stale_checkpoint_and_inactive_progress_have_independent_ages(self):
        old = OBS_NOW - THRESHOLD
        self.assertEqual(self.observe(checkpoint_recorded_at=old), (WatchdogSignal.CHECKPOINT_STALE,))
        self.assertEqual(self.observe(material_progress_observed_at=old), (WatchdogSignal.PROGRESS_INACTIVE,))
        self.assertEqual(self.observe(checkpoint_recorded_at=old, material_progress_observed_at=old),
                         (WatchdogSignal.CHECKPOINT_STALE, WatchdogSignal.PROGRESS_INACTIVE))
        self.assertEqual(self.observe(checkpoint_recorded_at=old + timedelta(seconds=1),
                                      material_progress_observed_at=old + timedelta(seconds=1)),
                         (WatchdogSignal.OBSERVATIONS_CURRENT,))

    def test_absent_evidence_is_unknown_and_never_counts_as_inactivity(self):
        self.assertEqual(self.observe(material_progress_observed_at=None), (WatchdogSignal.OBSERVATION_UNKNOWN,))
        self.assertEqual(self.observe(checkpoint_recorded_at=OBS_NOW - THRESHOLD,
                                      material_progress_observed_at=None),
                         (WatchdogSignal.CHECKPOINT_STALE, WatchdogSignal.OBSERVATION_UNKNOWN))
        for absent in ("stale_after", "separately_held_checkpoint", "claim_marker"):
            with self.subTest(absent=absent):
                self.assertEqual(self.observe(**{absent: None}), (WatchdogSignal.OBSERVATION_UNKNOWN,))

    def test_conflicting_bytes_scope_or_clock_never_report_current_or_recovery(self):
        wrong_task = project_serial_task(fictional_task_record("foreign-watchdog-task"))
        for kwargs in (
            {"checkpoint_bytes": self.packet.body + b" "},
            {"claim_marker": b"foreign marker"},
            {"view": wrong_task},
            {"checkpoint_recorded_at": OBS_NOW + timedelta(seconds=1)},
            {"material_progress_observed_at": OBS_NOW.replace(tzinfo=None)},
        ):
            with self.subTest(keys=tuple(kwargs)):
                self.assertEqual(self.observe(**kwargs), (WatchdogSignal.STATE_INCONSISTENT,))
