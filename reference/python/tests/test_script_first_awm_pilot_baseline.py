"""SF-111: one measured baseline for a fictional readback, not AWM operation data."""
from dataclasses import asdict, dataclass, replace
import json
import os
from time import perf_counter_ns
import unittest
from unittest.mock import patch

import test_script_first_fixture_execution as stock
from test_script_first_fixture_selection import _id, fixture_contract, held_fixture_review


FICTITIOUS_RECEIPT = (
    ("schema", "example.awm-monitor-receipt/1"),
    ("profile", "fictional-origin-a"),
    ("observation", "HTTP_CONFIRMED"),
    ("tls", "VERIFIED"),
)


@dataclass(frozen=True, slots=True)
class PilotBaselineObservation:
    scope: str
    eligible_operations: int
    deterministic_operations_without_llm: int
    stock_readbacks: int
    local_fixture_wall_ns: int
    receipt_sha256: str
    view_sha256: str
    evidence_rows: int
    provider_calls_within_fixture: int
    user_prompts_within_fixture: int
    historical_owner_interventions: int | None = None
    historical_baseline_ns: int | None = None
    provider_tokens: int | None = None
    provider_cost: str | None = None


def pilot_fixture_inputs():
    manifest, constraints = stock._fixture_inputs()
    old_event, = manifest.events
    receipt_sha = stock._digest(FICTITIOUS_RECEIPT)
    event = replace(
        old_event, subject_id=_id("fictional-observation", "one-monitor-receipt"),
        version_id=_id("fictional-observation-version", "sha256-" + receipt_sha),
        semantic_type="example.awm-monitor-receipt",
    )
    replacements = {old_event.subject_id: event.subject_id, old_event.version_id: event.version_id}
    manifest = replace(
        manifest, events=(event,), event_types=(("example.awm-monitor-receipt", "1"),),
        provenance_refs=tuple(replacements.get(identity, identity) for identity in manifest.provenance_refs),
    )
    constraints = tuple((replacements.get(identity, identity), purpose, rights, classification)
                        for identity, purpose, rights, classification in constraints)
    return manifest, constraints, receipt_sha


def observe_local_pilot_baseline(*, with_view=False):
    manifest, constraints, receipt_sha = pilot_fixture_inputs()
    source = stock._input_record(manifest, constraints)
    held = held_fixture_review(material_inputs=(source,))
    candidate = fixture_contract()
    with patch.object(stock, "consume_reconstruction", wraps=stock.consume_reconstruction) as adapter:
        started = perf_counter_ns()
        result = stock._inspect_one_fixture(candidate, held=held, input_record=source,
                                            manifest=manifest, constraints=constraints)
        elapsed = perf_counter_ns() - started
    event, = manifest.events
    if not result.complete or adapter.call_count != 1 or not any(
        item.version_id == event.version_id for item in result.evidence
    ):
        raise RuntimeError("one exact fictional readback is required, not synthetic success by declaration")
    view_digest = stock._digest(tuple((item.role, item.version_id.value, item.availability.value)
                                    for item in result.evidence))
    sample = PilotBaselineObservation(
        "one capability readback over one fictional receipt", 1, 1, adapter.call_count, elapsed,
        receipt_sha, view_digest, len(result.evidence), 0, 0,
    )
    return (sample, result) if with_view else sample


class LocalPilotBaselineTests(unittest.TestCase):
    def test_one_local_receipt_readback_is_a_measured_denominator_not_live_history(self):
        result = observe_local_pilot_baseline()
        self.assertEqual((result.eligible_operations, result.deterministic_operations_without_llm, result.stock_readbacks),
                         (1, 1, 1))
        self.assertGreater(result.local_fixture_wall_ns, 0)
        self.assertEqual(result.receipt_sha256, stock._digest(FICTITIOUS_RECEIPT))
        self.assertEqual(result.evidence_rows, 5)
        self.assertEqual((result.provider_calls_within_fixture, result.user_prompts_within_fixture), (0, 0))
        self.assertEqual((result.historical_owner_interventions, result.historical_baseline_ns,
                          result.provider_tokens, result.provider_cost), (None,) * 4)
        if os.environ.get("ARVECTUM_REF_TEST_MEASURE") == "1":
            print(json.dumps(asdict(result), sort_keys=True), flush=True)
