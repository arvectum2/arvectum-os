"""Cross-repository source check, run with exact AWM revision on PYTHONPATH.

No online operations, no deployed provider or actual receipt is used.
"""
from pathlib import Path
import hashlib
import unittest

from ops.owned_site.paired_release_transaction import (
    Action, Coordinator, Journal, OperationResult, Outcome, Pair, Phase, Snapshot,
    Verification, VerificationStatus,
)
import test_homepage_native_release_provider as fixture_tests


class CrossServiceFixture:
    def __init__(self, previous, candidate):
        self.before, self.after = previous, candidate
        self.active = previous
        self.operations = {}
        self.sent = []
        self.journal = None

    def _effect(self, action, request):
        if request.operation_id in self.operations:
            raise AssertionError("duplicate operation")
        self.sent.append(action)
        self.operations[request.operation_id] = OperationResult(
            request.operation_id, Outcome.SUCCEEDED, "cross-fixture-operation",
            "2026-01-01T12:00:00Z")

    def prepare(self, request, execution):
        self._effect(Action.PREPARE, request)

    def switch(self, request, execution):
        self._effect(Action.SWITCH, request)
        self.active = self.after

    def rollback(self, request, execution):
        self._effect(Action.ROLLBACK, request)
        self.active = self.before

    def observe(self, release):
        return Snapshot(self.active, self.after, True)

    def operation_result(self, request):
        return self.operations.get(request.operation_id, OperationResult(request.operation_id, Outcome.UNKNOWN))

    def reconcile_pre_effect(self, request):
        state = self.journal.current()
        expected_phase = {Action.PREPARE: Phase.PREPARE_PENDING, Action.SWITCH: Phase.SWITCH_PENDING,
                          Action.ROLLBACK: Phase.ROLLBACK_PENDING}[request.action]
        if not (state.phase is expected_phase and state.operation_id == request.operation_id and
                state.review_sha256 == request.release.review_sha256 and
                state.decision_sha256 == hashlib.sha256(request.decision_ref.encode()).hexdigest()):
            raise fixture_tests.ReleaseUnavailable("no fixture pending proof; no fence")
        if request.operation_id not in self.operations:
            self.operations[request.operation_id] = OperationResult(
                request.operation_id, Outcome.CANCELLED_NO_EFFECT, "cross-fixture-fenced-no-effect",
                "2026-01-01T12:01:00Z")
        return self.operations[request.operation_id]

    def verify_first_cycle(self, request, after):
        return Verification(request.operation_id, VerificationStatus.PASSED, self.after,
                            "2026-01-01T12:08:00Z", "cross-fixture-receipt")


class NativeCrossContract(unittest.TestCase):
    def build(self):
        fixture = fixture_tests.NativeProviderTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        before = Pair(**fixture.review["previous"])
        after = Pair(**fixture.review["candidate"])
        service = CrossServiceFixture(before, after)
        fixture.provider.service = service
        journal = Journal(Path(fixture.temp.name).resolve() / "cross-journal.sqlite")
        service.journal = journal
        c = Coordinator(journal, fixture.provider, fixture.review, fixture_tests.canonical_decision_ref(fixture.decision))
        return fixture, service, c

    def test_awms_actual_coordinator_and_os_provider(self):
        fixture, service, c = self.build()
        for action, expected in ((Action.PREPARE, Phase.PREPARED),
                                 (Action.SWITCH, Phase.AWAIT_RECEIPT)):
            fixture.ready(c.request(action))
            c.start(action)
            self.assertEqual(c.reconcile().phase, expected)
        self.assertEqual(c.verify().phase, Phase.VERIFIED)
        fixture.ready(c.request(Action.ROLLBACK))
        c.start(Action.ROLLBACK)
        self.assertEqual(c.reconcile().phase, Phase.ROLLED_BACK)
        self.assertEqual(service.sent, list(Action))

    def test_pre_effect_denial_requires_explicit_native_fence(self):
        fixture, service, c = self.build()
        request = c.request(Action.PREPARE)
        with self.assertRaises(fixture_tests.ReleaseUnavailable):
            fixture.provider.reconcile_pre_effect(request)
        self.assertEqual(service.operations, {})
        fixture.authority.approval = None
        with self.assertRaises(fixture_tests.ReleaseUnavailable):
            c.start(Action.PREPARE)
        self.assertEqual(c.state().phase, Phase.PREPARE_PENDING)
        self.assertEqual(c.reconcile().phase, Phase.PREPARE_PENDING)
        result = fixture.provider.reconcile_pre_effect(request)
        self.assertEqual(result.outcome, Outcome.CANCELLED_NO_EFFECT)
        self.assertEqual(c.reconcile().phase, Phase.ABANDONED)
        self.assertEqual(service.sent, [])


if __name__ == "__main__":
    unittest.main()
