"""SF-114: the same deterministic receipt remains usable with no model port."""
from dataclasses import asdict, replace
import json
import os
import unittest
from unittest.mock import Mock

from test_script_first_awm_pilot_baseline import observe_local_pilot_baseline
import test_script_first_resource_policy as policy
from test_script_first_resource_routing import _exercise_reference_route


class LocalPilotWithoutModelTests(unittest.TestCase):
    def setUp(self):
        sample = policy.ReferenceResourcePolicyMappingTests()
        sample.setUp()
        self.nominal = replace(sample.draft, software=policy._Software.EXACT_QUALITY,
                               intellectual_resource=policy._Resource.UNAVAILABLE)
        self.forbidden_model = Mock(side_effect=AssertionError("no intellectual executor in fixture"))

    def test_existing_readback_sequence_completes_and_never_uses_unavailable_model(self):
        measurements = []

        def software():
            sample, view = observe_local_pilot_baseline(with_view=True)
            measurements.append(sample)
            return view

        route, view = _exercise_reference_route(self.nominal, software=software, draft=self.forbidden_model)
        self.assertEqual(route, "S1_REFERENCE")
        self.assertTrue(view.complete)
        sample, = measurements
        self.assertEqual((sample.eligible_operations, sample.deterministic_operations_without_llm,
                          sample.stock_readbacks, sample.evidence_rows), (1, 1, 1, 5))
        self.assertEqual(sample.receipt_sha256, "514108d4ebda4840c76920a5393a9e0cc912be197ff8066f5b493a687146af0a")
        self.assertEqual(sample.view_sha256, "d181847bab26d7e5f54b50517407568a11eac52878e52471431298de0f976e05")
        self.forbidden_model.assert_not_called()
        if os.environ.get("ARVECTUM_REF_TEST_MEASURE") == "1":
            print(json.dumps({"reference_route": route, "model_port_calls": self.forbidden_model.call_count,
                              **asdict(sample)}, sort_keys=True), flush=True)

    def test_no_eligible_software_with_unavailable_model_stops_without_any_callback(self):
        no_software = replace(self.nominal, software=policy._Software.PROVEN_ABSENT)
        software = Mock(side_effect=AssertionError("no authorized deterministic executable in fixture"))
        self.assertEqual(_exercise_reference_route(no_software, software=software, draft=self.forbidden_model),
                         ("HOLD_INTELLECTUAL", None))
        software.assert_not_called()
        self.forbidden_model.assert_not_called()
