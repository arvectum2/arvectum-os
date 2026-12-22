"""SF-082: measure exactly one existing isolated CAP-004 fixture call."""
from contextlib import ExitStack
from dataclasses import asdict, dataclass
import json
import os
import sys
from time import perf_counter_ns, process_time_ns
import unittest
from unittest.mock import patch

import test_script_first_fixture_execution as fixture


@dataclass(frozen=True, slots=True)
class ReferenceMeasurement:
    schema: str
    local_operation_wall_ns: int
    local_operation_cpu_ns: int
    selector_calls: int
    dependency_resolution_calls: int
    reconstruction_calls: int
    network_attempts: int
    subprocess_attempts: int
    write_attempts: int
    provider_model_calls_in_fixture: int
    fixture_result_sha256: str
    evidence_rows: int
    provider_token_count: int | None = None
    provider_cost: str | None = None
    session_platform_quota: str | None = None
    remote_control_quota: str | None = None


def measure_one_reference_operation():
    """Count real local API calls; provider and supervisor measurements remain distinct."""
    events = {"network": 0, "process": 0, "write": 0}
    active = False

    def audit(event, args):
        if not active:
            return
        category = None
        if event.startswith("socket."):
            category = "network"
        elif event.startswith("subprocess.") or event in {"os.system", "os.fork", "os.posix_spawn"}:
            category = "process"
        elif ((event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
              or event in {"os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.link", "os.symlink",
                           "os.chmod", "os.truncate"}):
            category = "write"
        if category is not None:
            events[category] += 1
            raise RuntimeError("local reference operation attempted an effect")

    sys.addaudithook(audit)
    surfaces = ("select_reference_fixture", "resolve_product_contract_dependencies", "consume_reconstruction")
    with ExitStack() as stack:
        probes = tuple(stack.enter_context(patch.object(fixture, name, wraps=getattr(fixture, name)))
                       for name in surfaces)
        active = True
        # Counts/clock include the existing local fixture demo (setup/check/result),
        # not process launch, evidence publication, ARC overhead or hosted time.
        wall, cpu = perf_counter_ns(), process_time_ns()
        try:
            result, digest, _ = fixture.run_reference_fixture_demo()
            elapsed_cpu = process_time_ns() - cpu
            elapsed_wall = perf_counter_ns() - wall
        finally:
            active = False
        calls = tuple(probe.call_count for probe in probes)
    if not result.complete or calls != (1, 1, 1):
        raise RuntimeError("reference measurement did not complete the exact single local operation")
    return ReferenceMeasurement(
        "script-first-reference-resource/1", elapsed_wall, elapsed_cpu, *calls,
        events["network"], events["process"], events["write"],
        # This measured fixture's only effect path is the audited local deterministic adapter.
        0, digest, len(result.evidence),
    )


class SingleReferenceResourceMeasurementTests(unittest.TestCase):
    def test_measured_one_existing_operation_without_inferred_provider_quotas(self):
        result = measure_one_reference_operation()
        self.assertGreater(result.local_operation_wall_ns, 0)
        self.assertGreaterEqual(result.local_operation_cpu_ns, 0)
        self.assertEqual((result.selector_calls, result.dependency_resolution_calls, result.reconstruction_calls),
                         (1, 1, 1))
        self.assertEqual((result.network_attempts, result.subprocess_attempts, result.write_attempts,
                          result.provider_model_calls_in_fixture), (0, 0, 0, 0))
        self.assertEqual(result.evidence_rows, 5)
        self.assertEqual(result.fixture_result_sha256,
                         "20c63b738a1fec5a1944770c14049d8a4d301ae113af0d7f13af64cb20b95ca4")
        self.assertEqual((result.provider_token_count, result.provider_cost,
                          result.session_platform_quota, result.remote_control_quota), (None,) * 4)
        if os.environ.get("ARVECTUM_REF_TEST_MEASURE") == "1":
            print(json.dumps(asdict(result), sort_keys=True), flush=True)
