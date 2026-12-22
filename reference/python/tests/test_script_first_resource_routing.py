"""SF-085: select real local reference software, do not bypass its existing gate."""
from dataclasses import replace
import unittest
from unittest.mock import Mock, patch

from arvectum_os_ref.governed_execution import GovernedGateKind
import test_script_first_fixture_execution as stock
import test_script_first_resource_policy as policy
from test_script_first_fixture_selection import NOW, fixture_contract, held_fixture_review


def _exercise_reference_route(case, *, software, draft):
    """A test-only control flow with scoped callbacks, no runtime/provider wiring."""
    route = policy._reference_table(case)
    if route in {"S0_REFERENCE", "S1_REFERENCE"}:
        try:
            result = software()
        except PermissionError:
            return "HOLD_STOCK_GATE", None
        return (route, result) if result.complete else ("HOLD_SOFTWARE_RESULT", None)
    if route == "A1_REFERENCE_DRAFT":
        return route, draft()
    return route, None


class ExistingDeterministicRouteTests(unittest.TestCase):
    def setUp(self):
        example = policy.ReferenceResourcePolicyMappingTests()
        example.setUp()
        self.draft_case = example.draft
        self.both_resources = replace(self.draft_case, software=policy._Software.EXACT_QUALITY)
        self.draft_port = Mock(side_effect=AssertionError("not an authorized fixture effect"))
        self.manifest, self.constraints = stock._fixture_inputs()
        self.input = stock._input_record(self.manifest, self.constraints)
        self.held = held_fixture_review(material_inputs=(self.input,))

    def software(self, held=None, manifest=None, candidate=None):
        return stock._inspect_one_fixture(
            fixture_contract() if candidate is None else candidate,
            held=self.held if held is None else held,
            input_record=self.input, manifest=self.manifest if manifest is None else manifest,
            constraints=self.constraints,
        )

    def test_stock_exact_software_is_chosen_with_intellectual_resource_nominally_present(self):
        with patch.object(stock, "consume_reconstruction", wraps=stock.consume_reconstruction) as adapter:
            route, result = _exercise_reference_route(
                self.both_resources, software=self.software, draft=self.draft_port,
            )
            self.assertEqual(route, "S1_REFERENCE")
            self.assertTrue(result.complete)
            self.assertEqual(len(result.evidence), 5)
            adapter.assert_called_once()
        self.draft_port.assert_not_called()

    def test_unverified_software_and_changed_model_cannot_become_fallback(self):
        software = Mock(side_effect=AssertionError("unreviewed software route"))
        for case, outcome in (
            (replace(self.draft_case, software=policy._Software.UNVERIFIED), "HOLD_QUALITY"),
            (replace(self.draft_case, proposed_model=replace(self.draft_case.held_model, effort="unreviewed")),
             "HOLD_INTELLECTUAL"),
            (replace(self.both_resources, authority=policy._Authority.UNKNOWN), "HOLD_SCOPE"),
        ):
            with self.subTest(outcome=outcome):
                self.assertEqual(_exercise_reference_route(case, software=software, draft=self.draft_port),
                                 (outcome, None))
        software.assert_not_called()
        self.draft_port.assert_not_called()

    def test_model_readiness_cannot_override_existing_stock_gate_or_exact_fixture_pins(self):
        denied = held_fixture_review(deny=GovernedGateKind.DATA_GOVERNANCE, material_inputs=(self.input,))
        outdated = replace(self.held, expires_at=NOW)
        changed = replace(self.manifest, operation_name="fictional.different-operation")
        contract = fixture_contract()
        alternate_contract = replace(
            contract, record=replace(contract.record, lifecycle_status="Draft"),
        )
        with patch.object(stock, "consume_reconstruction", wraps=stock.consume_reconstruction) as adapter:
            for kwargs in ({"held": denied}, {"held": outdated}, {"manifest": changed},
                           {"candidate": alternate_contract}):
                with self.subTest(changed=tuple(kwargs)):
                    self.assertEqual(
                        _exercise_reference_route(
                            self.both_resources, software=lambda: self.software(**kwargs), draft=self.draft_port,
                        ),
                        ("HOLD_STOCK_GATE", None),
                    )
            adapter.assert_not_called()
        self.draft_port.assert_not_called()
