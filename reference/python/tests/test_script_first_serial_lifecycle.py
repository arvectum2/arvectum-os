"""SF-058: compose the existing guarded serial lifecycle in one fictional fixture."""
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from arvectum_os_ref.canonical_lineage import CanonicalLineage
from arvectum_os_ref.executor_policy_reference import (
    ExecutorFixtureScope, ExecutorPolicySource, project_executor_policy_v2,
)
from arvectum_os_ref.governed_execution import (
    GovernedExecutionLifecycle, GovernedExecutionLineage, admit_ready_execution, transition_governed_execution,
)
from arvectum_os_ref.serial_task_claim import CLAIM_NAME, ReferenceClaimState, claim_reference_task
from arvectum_os_ref.serial_task_reference import SerialTaskProjectionError, project_serial_task
from arvectum_os_ref.serial_task_selection import (
    ReferenceQueueAuthority, SerialQueueCandidate, SerialSelectionState, select_next_reference_task,
)
from test_script_first_executor_policy import policy_source_fixture
from test_script_first_fixture_execution import _digest, _fixture_inputs, _input_record, _inspect_one_fixture
from test_script_first_fixture_selection import NOW, START, _id, fixture_contract, held_fixture_review
import test_script_first_serial_restart as native
import test_script_first_serial_task as transition


class SerialReferenceLifecycleTests(unittest.TestCase):
    def test_held_then_corrected_fixture_has_a_single_real_completion(self):
        start = transition.fictional_task_record("restart-reference")
        root_view = project_serial_task(start)
        review = held_fixture_review(material_inputs=(start,))
        scope = ExecutorFixtureScope(organization=start.organization, operation_name=root_view.operation_name)
        source = ExecutorPolicySource(revision="a" * 40, sha256="1" * 64)
        policy = project_executor_policy_v2(policy_source_fixture(), scope=scope, source=source)
        held_policy = project_executor_policy_v2(policy_source_fixture(), scope=scope, source=source)

        def select(view, *, reviewed=()):
            order = (SerialQueueCandidate(view, 1, ReferenceQueueAuthority.AUTO),)
            return select_next_reference_task(
                order, organization=start.organization, independently_held_order=order,
                independently_reviewed_passes=reviewed, current_policy=policy,
                independently_held_policy=held_policy, available_contracts=(fixture_contract(),),
                held_review=review, now=NOW,
            )

        chosen = select(root_view)
        self.assertEqual((chosen.state, chosen.task), (SerialSelectionState.NEXT, root_view.task))
        with TemporaryDirectory(prefix="script-first-claim-fixture.") as home:
            root = Path(home).resolve()
            code, receipt = native.SerialFreshProcessRestartTests.run_native("author", root, "transient")
            self.assertEqual(code, 75)
            before = {x.name: x.read_bytes() for x in root.iterdir()}
            # Independently reviewed canonical versions do not rewrite the original claim/checkpoint.
            transitions = transition.SerialTaskTransitionTests
            active = transitions.next_record(start, "first-active", "IN_PROGRESS", 0.1)
            history = transitions.verify(CanonicalLineage((start,)), active)
            blocked = transitions.next_record(active, "held", "BLOCKED", 0.2)
            history = transitions.verify(history, blocked)
            self.assertEqual(select(project_serial_task(blocked)).state, SerialSelectionState.HOLD)
            with self.assertRaises(SerialTaskProjectionError):
                transitions.verify(history, transitions.next_record(blocked, "illegal-pass", "PASS", 0.3))
            code, resumed = native.SerialFreshProcessRestartTests.run_native("resume", root, "transient", held=receipt)
            self.assertEqual((code, resumed["status"], resumed["next_action"]),
                             (0, "VERIFIED_RECORD_ONLY", "AWAIT_REVIEW"))
            self.assertNotEqual(resumed["pid"], receipt["pid"])
            self.assertIn("simulated temporary", resumed["blocker"])
            _, claim_scope = native._scope(root)
            self.assertEqual(claim_reference_task(chosen, held=claim_scope).state, ReferenceClaimState.BUSY)

            corrected = transitions.next_record(blocked, "corrected", "IN_PROGRESS", 0.3)
            history = transitions.verify(history, corrected)

            manifest, constraints = _fixture_inputs()
            pinned_input = _input_record(manifest, constraints)
            eligible, created = held_fixture_review(material_inputs=(corrected, pinned_input), with_created=True)
            actor = eligible.request.access.actor
            ready = admit_ready_execution(
                eligible.execution, decisions=eligible.decisions, actor=actor,
                version_id=_id("execution-version", "lifecycle-ready"), created_at=START + timedelta(seconds=3),
            )
            running = transition_governed_execution(
                ready, lifecycle=GovernedExecutionLifecycle.RUNNING, actor=actor,
                version_id=_id("execution-version", "lifecycle-running"), created_at=START + timedelta(seconds=4),
            )
            result = _inspect_one_fixture(fixture_contract(), held=eligible, input_record=pinned_input,
                                          manifest=manifest, constraints=constraints)
            self.assertTrue(result.complete)
            self.assertEqual(len(result.evidence), 5)
            success = transition_governed_execution(
                running, lifecycle=GovernedExecutionLifecycle.SUCCEEDED, actor=actor,
                version_id=_id("execution-version", "lifecycle-success"), created_at=START + timedelta(seconds=5),
            )
            execution = GovernedExecutionLineage((created, eligible.execution, ready, running, success))
            helper = transitions()
            helper.active = corrected
            exact_result = replace(helper.criterion_result(success), integrity_metadata=(
                ("observed-fictitious-view-sha256", _digest(
                    [(item.role, item.version_id.value, item.availability.value) for item in result.evidence]
                )),
            ))
            evidence = (exact_result,)
            terminal = helper.closed_record(success, evidence)
            verified = transitions.verify(history, terminal, proposed_evidence=evidence,
                                          independently_held_evidence=evidence, completed_execution=execution)
            finished = project_serial_task(verified.head, evidence=evidence)
            self.assertEqual(select(finished, reviewed=(finished,)).state, SerialSelectionState.EMPTY)
            self.assertEqual([item.lifecycle_status for item in verified.records],
                             ["OPEN", "IN_PROGRESS", "BLOCKED", "IN_PROGRESS", "PASS"])
            self.assertIn(CLAIM_NAME, before)
            self.assertEqual({x.name: x.read_bytes() for x in root.iterdir()}, before)
