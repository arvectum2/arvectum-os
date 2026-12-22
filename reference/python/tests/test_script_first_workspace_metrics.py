"""SF-102: scoped source counts, unknowns, and exact denominators, without UI."""
from dataclasses import replace
from datetime import timedelta
import json
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.reference_workspace_metrics import (
    HeldWorkspaceMetricsSource, METRICS_SCHEMA, METRICS_SEMANTIC, METRICS_SOURCE_SCOPE,
    ReferenceWorkspaceMetricsError, project_workspace_reference_metrics,
)
from arvectum_os_ref.serial_task_reference import identity_token
from test_script_first_fixture_selection import START, _id, fixture_contract, held_fixture_review


class WorkspaceReferenceMetricsTests(unittest.TestCase):
    def setUp(self):
        self.start, self.end = START, START + timedelta(seconds=8)
        record = fixture_contract().record
        self.execution = GovernedVersionPin.from_record(held_fixture_review().execution.record)
        self.basis = replace(
            record, subject_id=_id("fictional-metrics", "workspace-summary"),
            version_id=_id("fictional-metrics-version", "workspace-summary-v1"),
            semantic_type=METRICS_SEMANTIC, authority_scope=METRICS_SOURCE_SCOPE,
            schema_version="reference-workspace-metrics-observation/1", lifecycle_status="Observed",
            created_at=self.end, provenance_refs=(self.execution.version_id,),
            payload=(("execution_version", identity_token(self.execution.version_id)),),
        )
        self.source = self.record(eligible_operations=3, deterministic_without_llm=2, provider_model_calls=0)
        self.held = HeldWorkspaceMetricsSource(record.organization, self.execution, self.start, self.end, self.source)

    def record(self, **counts):
        return replace(self.basis, payload=self.basis.payload + tuple((k, str(v)) for k, v in counts.items()))

    def project(self, source):
        return json.loads(project_workspace_reference_metrics(source, held=replace(self.held, observation=source)))

    def test_measured_zero_and_missing_source_are_distinct_no_estimation(self):
        read = json.loads(project_workspace_reference_metrics(self.source, held=self.held))
        self.assertEqual((read["schema"], read["source_state"]), (METRICS_SCHEMA, "OBSERVED_PARTIAL"))
        self.assertEqual(read["metrics"]["provider_model_calls"], 0)
        self.assertIsNone(read["metrics"]["provider_tokens"])
        self.assertIsNone(read["metrics"]["provider_cost"])
        self.assertFalse(read["canonical_authority"] or read["execution_authorized"])
        empty = json.loads(project_workspace_reference_metrics(None, held=self.held))
        self.assertEqual(empty["source_state"], "UNKNOWN_MISSING")
        self.assertIsNone(empty["source_version"])
        self.assertTrue(all(value is None for value in empty["metrics"].values()))

    def test_ratio_only_from_reported_same_source_counts_and_meaningful_denominator(self):
        examples = (
            (self.source, "OBSERVED_RATIO", {"numerator": 2, "denominator": 3}),
            (self.record(eligible_operations=3, deterministic_without_llm=0),
             "OBSERVED_RATIO", {"numerator": 0, "denominator": 3}),
            (self.record(eligible_operations=0, deterministic_without_llm=0), "NO_ELIGIBLE_OPERATIONS", None),
            (self.record(eligible_operations=3), "UNKNOWN", None),
            (self.record(deterministic_without_llm=0), "UNKNOWN", None),
        )
        for source, state, ratio in examples:
            with self.subTest(state=state, ratio=ratio):
                result = self.project(source)
                self.assertEqual(result["deterministic_share_state"], state)
                self.assertEqual(result["metrics"]["deterministic_share"], ratio)

    def test_false_denominator_wrong_window_and_unsupported_equivalent_pins_fail_closed(self):
        duplicate_field = replace(self.source, payload=(*self.source.payload, ("eligible_operations", "3")))
        wrong_source = replace(self.source, provenance_refs=(_id("execution-version", "other-execution"),))
        for source in (
            self.record(eligible_operations=2, deterministic_without_llm=3),
            self.record(provider_model_calls=True), self.record(provider_tokens=-1),
            self.record(provider_tokens="000"), duplicate_field, wrong_source,
            replace(self.source, created_at=self.end + timedelta(microseconds=1)),
            replace(self.source, created_at=self.end - timedelta(microseconds=1)),
        ):
            with self.subTest(payload=source.payload):
                with self.assertRaises(ReferenceWorkspaceMetricsError):
                    self.project(source)
        edited_same_id = replace(self.source, payload=(*self.source.payload, ("provider_tokens", "2")))
        with self.assertRaises(ReferenceWorkspaceMetricsError):
            project_workspace_reference_metrics(edited_same_id, held=self.held)
