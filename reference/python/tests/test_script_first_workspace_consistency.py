"""SF-103: compare fixture view bytes to exact sources and suppress stale values."""
from dataclasses import replace
from datetime import timedelta
import json
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.reference_workspace_consistency import (
    HeldWorkspaceReferenceRead, ReferencePaneState, compare_workspace_reference_views,
)
from arvectum_os_ref.reference_workspace_metrics import HeldWorkspaceMetricsSource, project_workspace_reference_metrics
from arvectum_os_ref.serial_task_reference import identity_token
from test_script_first_fixture_selection import START, _id
import test_script_first_workspace_metrics as metrics
import test_script_first_workspace_task_view as tasks


class WorkspaceReferenceConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.task_case = tasks.WorkspaceReferenceTaskViewTests()
        self.task_case.setUp()
        self.task = self.task_case.task
        self.task_view = self.task_case.project()
        f = metrics.WorkspaceReferenceMetricsTests()
        f.setUp()
        pin = GovernedVersionPin.from_record(self.task_case.execution.record)
        observed = replace(
            f.source, provenance_refs=(pin.version_id,),
            payload=(("execution_version", identity_token(pin.version_id)), *f.source.payload[1:]),
        )
        self.metrics_source = HeldWorkspaceMetricsSource(self.task.organization, pin, f.start, f.end, observed)
        self.metrics_view = project_workspace_reference_metrics(observed, held=self.metrics_source)
        self.held = HeldWorkspaceReferenceRead(
            self.task_case.held, self.task_case.checkpoint.body, self.task_case.marker, timedelta(seconds=10),
            self.metrics_source, timedelta(seconds=2),
        )
        self.at = START + timedelta(seconds=9)

    def compare(self, **overrides):
        args = dict(current_task=self.task, task_view=self.task_view, metrics_view=self.metrics_view,
                    held=self.held, evaluated_at=self.at)
        args.update(overrides)
        return compare_workspace_reference_views(**args)

    def test_current_exact_authoritative_fixture_and_actual_observed_null_zero_distinction(self):
        result = self.compare()
        self.assertEqual((result.task_state, result.metrics_state), (ReferencePaneState.CURRENT,) * 2)
        self.assertEqual((result.task_view, result.metrics_view), (self.task_view, self.metrics_view))
        self.assertEqual(json.loads(result.task_view)["task"]["status"], self.task.lifecycle_status)
        counts = json.loads(result.metrics_view)["metrics"]
        self.assertEqual(counts["provider_model_calls"], 0)
        self.assertIsNone(counts["provider_tokens"])
        self.assertEqual(counts["deterministic_share"], {"numerator": 2, "denominator": 3})

    def test_new_task_revision_missing_canonical_and_stale_or_future_snapshots_clear_values(self):
        new_task = replace(
            self.task, version_id=_id("fictional-task-version", "workspace-view-v2"),
            predecessor_version_id=self.task.version_id,
        )
        same_pin_edit = replace(self.task, lifecycle_status="BLOCKED")
        cases = (
            ({"current_task": new_task}, ReferencePaneState.STALE_REVISION),
            ({"current_task": same_pin_edit}, ReferencePaneState.UNKNOWN_UNVERIFIED),
            ({"current_task": None}, ReferencePaneState.UNKNOWN_MISSING),
            ({"task_view": None}, ReferencePaneState.UNKNOWN_MISSING),
            ({"evaluated_at": START + timedelta(seconds=18)}, ReferencePaneState.STALE_AGE),
            ({"evaluated_at": START + timedelta(seconds=7)}, ReferencePaneState.UNKNOWN_TIME),
            ({"task_view": self.task_view.replace(b"IN_PROGRESS", b"BLOCKED")}, ReferencePaneState.UNKNOWN_UNVERIFIED),
        )
        for overrides, task_state in cases:
            with self.subTest(keys=tuple(overrides), task_state=task_state):
                result = self.compare(**overrides)
                self.assertIs(result.task_state, task_state)
                self.assertIsNone(result.task_view)
                self.assertIsNone(result.metrics_view)
                self.assertIsNot(result.metrics_state, ReferencePaneState.CURRENT)

    def test_metrics_scope_and_time_cannot_contaminate_current_task_view(self):
        absent = replace(self.metrics_source, observation=None)
        other_execution = replace(self.metrics_source.execution, version_id=_id("execution-version", "foreign"))
        foreign = replace(self.metrics_source, execution=other_execution)
        after_task_cut = replace(self.metrics_source, window_end=START + timedelta(seconds=9))
        cases = (
            ({"metrics_view": None}, ReferencePaneState.UNKNOWN_MISSING),
            ({"held": replace(self.held, metrics_source=absent)}, ReferencePaneState.UNKNOWN_MISSING),
            ({"held": replace(self.held, metrics_source=foreign)}, ReferencePaneState.UNKNOWN_UNVERIFIED),
            ({"held": replace(self.held, metrics_source=after_task_cut)}, ReferencePaneState.UNKNOWN_UNVERIFIED),
            ({"evaluated_at": START + timedelta(seconds=10)}, ReferencePaneState.STALE_AGE),
            ({"metrics_view": self.metrics_view+b" "}, ReferencePaneState.UNKNOWN_UNVERIFIED),
        )
        for overrides, metric_state in cases:
            with self.subTest(keys=tuple(overrides), metric_state=metric_state):
                result = self.compare(**overrides)
                self.assertIs(result.task_state, ReferencePaneState.CURRENT)
                self.assertEqual(result.task_view, self.task_view)
                self.assertIs(result.metrics_state, metric_state)
                self.assertIsNone(result.metrics_view)
