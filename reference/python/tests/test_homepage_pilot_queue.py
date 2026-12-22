"""Native disposable SQLite fixture; no real page, adapter or browser."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from arvectum_os_ref.homepage_pilot_queue import (
    DB, Observation, Scope, consume, initialize, read, submit,
)


MOMENT = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
RECORDED = "2026-01-01T12:00:00Z"
SCOPE = Scope("a" * 64, "b" * 64, "c" * 64, ("fixture/one", "fixture/two"))


def clock():
    return MOMENT


def observed(target, *, tls="VERIFIED", code=200, render="UNKNOWN", when=RECORDED):
    return Observation(target, when, tls, code, render, sha256(target.encode()).hexdigest())


class HomepagePilotTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="awm-homepage-pilot.")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve()
        initialize(self.root)

    def submit(self, request="task-1", scope=SCOPE):
        return submit(self.root, request, scope=scope).status

    def test_one_manual_batch_and_byte_identical_readback(self):
        calls = []
        self.assertEqual(self.submit(), "PENDING")
        self.assertEqual(self.submit(), "PENDING")
        self.assertEqual(self.submit("task-2"), "HOLD_PREDECESSOR")

        def adapter(ids):
            calls.append(ids)
            self.assertEqual(read(self.root, "task-1", scope=SCOPE).status, "HOLD_NO_REPLAY")
            # A second claimant while the first observer is active.
            concurrent = consume(self.root, "task-1", scope=SCOPE, observer=adapter, clock=clock)
            self.assertEqual(concurrent.status, "HOLD_NO_REPLAY")
            return observed(ids[0], render="PAINTED"), observed(ids[1], tls="UNTRUSTED", code=None)

        first = consume(self.root, "task-1", scope=SCOPE, observer=adapter, clock=clock)
        self.assertEqual(first.status, "COMPLETED")
        self.assertEqual(read(self.root, "task-1", scope=SCOPE), first)
        self.assertEqual(consume(self.root, "task-1", scope=SCOPE, observer=adapter, clock=clock), first)
        self.assertEqual(calls, [SCOPE.targets])
        body = json.loads(first.receipt)
        self.assertEqual(body["observations"][0]["render"], "PAINTED")
        self.assertIsNone(body["observations"][1]["http"])
        self.assertEqual(body["observations"][1]["render"], "UNKNOWN")
        self.assertEqual(self.submit("task-2"), "PENDING")

    def test_no_adapter_and_scope_conflict_do_not_claim(self):
        self.assertEqual(self.submit(), "PENDING")
        self.assertEqual(consume(self.root, "task-1", scope=SCOPE, observer=None, clock=clock).status,
                         "HOLD_NO_APPROVED_ADAPTER")
        altered = Scope(SCOPE.contract_sha256, "e" * 64, SCOPE.profile_sha256, SCOPE.targets)
        self.assertEqual(self.submit(scope=altered), "SCOPE_CONFLICT")
        self.assertEqual(read(self.root, "task-1", scope=SCOPE).status, "PENDING")

    def test_http_200_without_render_is_not_rendered(self):
        self.submit()
        first = consume(self.root, "task-1", scope=SCOPE, clock=clock,
                        observer=lambda ids: tuple(observed(item, render="UNSUPPORTED") for item in ids))
        self.assertEqual(first.status, "COMPLETED")
        self.assertEqual([item["render"] for item in json.loads(first.receipt)["observations"]],
                         ["UNSUPPORTED", "UNSUPPORTED"])

    def test_blocked_assets_produce_partial_not_healthy(self):
        self.submit()
        first = consume(self.root, "task-1", scope=SCOPE, clock=clock,
                        observer=lambda ids: (observed(ids[0], render="PARTIAL"),
                                              observed(ids[1], code=302)))
        self.assertEqual(first.status, "COMPLETED")
        rows = json.loads(first.receipt)["observations"]
        self.assertEqual([(row["http"], row["render"]) for row in rows],
                         [(200, "PARTIAL"), (302, "UNKNOWN")])

    def test_invalid_observation_and_following_id_hold(self):
        self.submit()
        first = consume(self.root, "task-1", scope=SCOPE, clock=clock,
                        observer=lambda ids: (observed(ids[0], tls="UNTRUSTED"), observed(ids[1])))
        self.assertEqual(first.status, "HOLD_NO_REPLAY")
        self.assertEqual(read(self.root, "task-1", scope=SCOPE).status, "HOLD_NO_REPLAY")
        self.assertEqual(self.submit("task-2"), "HOLD_PREDECESSOR")

    def test_real_process_exit_after_claim_never_dispatches_again(self):
        self.submit()
        script = """
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
from arvectum_os_ref.homepage_pilot_queue import Scope, consume
scope = Scope('a'*64, 'b'*64, 'c'*64, ('fixture/one', 'fixture/two'))
consume(Path(sys.argv[1]), 'task-1', scope=scope, observer=lambda _: os._exit(41),
        clock=lambda: datetime(2026,1,1,12,tzinfo=timezone.utc))
"""
        finished = subprocess.run([sys.executable, "-E", "-s", "-B", "-c", script, str(self.root)],
                                  check=False, capture_output=True, timeout=10)
        self.assertEqual((finished.returncode, finished.stdout, finished.stderr), (41, b"", b""))
        def forbidden(_):
            self.fail("must not invoke after uncertain dispatch")
        self.assertEqual(consume(self.root, "task-1", scope=SCOPE, observer=forbidden, clock=clock).status,
                         "HOLD_NO_REPLAY")
        self.assertEqual(self.submit("task-2"), "HOLD_PREDECESSOR")

    def test_existing_database_and_link_are_never_selected(self):
        with self.assertRaises(FileExistsError):
            initialize(self.root)
        other = self.root / "untouched"
        os.link(self.root / DB, other)
        with self.assertRaises(ValueError):
            read(self.root, "task-1", scope=SCOPE)
        self.assertTrue(other.is_file())
