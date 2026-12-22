"""Real pipes/internal SQLite, not a browser, transport endpoint, or admission."""
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import unittest

from arvectum_os_ref.homepage_pilot_bridge import ADMISSION, READY, RETURN, TARGETS, read_one, run_one
from arvectum_os_ref.homepage_pilot_queue import _encoded, initialize

WHEN = datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc)
RENDERER = "d" * 64


class FixedHomepageBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="awm-homepage-pilot.")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        initialize(self.root)
        self.document = {
            "schema": ADMISSION, "request_id": "manual-fixture", "targets": list(TARGETS),
            "contract_sha256": "a"*64, "source_sha256": "b"*64, "profile_sha256": "c"*64,
            "renderer_sha256": RENDERER, "not_before_utc": "2026-01-01T00:00:00Z",
            "expires_utc": "2026-01-01T00:02:00Z",
        }

    def held(self, **changes):
        raw = _encoded(self.document)
        result = {"admission": raw, "held_admission": sha256(raw).hexdigest(), "held_renderer": RENDERER}
        result.update(changes)
        return result

    def pipe_round(self, mutate=None):
        outbound_read, outbound_write = os.pipe()
        inbound_read, inbound_write = os.pipe()
        witness = {}

        def producer():
            with os.fdopen(outbound_read, "rb") as ready_port, os.fdopen(inbound_write, "wb") as output:
                ready = json.loads(ready_port.readline(8193))
                witness["ready"] = ready
                witness["state_before_return"] = read_one(self.root, **self.held()).status
                packet = {
                    **ready, "schema": RETURN,
                    "observations": [
                        {"target": target, "tls": "VERIFIED", "http": 200, "render": "PARTIAL",
                         "observed_utc": "2026-01-01T00:01:00Z",
                         "evidence_sha256": sha256(target.encode()).hexdigest()}
                        for target in TARGETS
                    ],
                }
                framed = _encoded(packet) if mutate is None else mutate(packet)
                if framed is not None:
                    witness["return_sha256"] = sha256(framed).hexdigest()
                    output.write(framed)
                    output.flush()

        thread = Thread(target=producer, daemon=True)
        thread.start()
        try:
            with os.fdopen(outbound_write, "wb") as to_renderer:
                result = run_one(self.root, **self.held(), from_renderer_fd=inbound_read,
                                 to_renderer=to_renderer, clock=lambda: WHEN)
        finally:
            os.close(inbound_read)
            thread.join(4)
        self.assertFalse(thread.is_alive(), "fixture must finish")
        return result, witness

    def test_actual_pipe_claim_return_and_readback_without_second_ready(self):
        result, witness = self.pipe_round()
        self.assertEqual(witness["ready"]["schema"], READY)
        self.assertEqual(witness["ready"]["targets"], list(TARGETS))
        self.assertEqual(witness["state_before_return"], "HOLD_NO_REPLAY")
        self.assertEqual(result.status, "COMPLETED")
        content = json.loads(result.receipt)
        self.assertEqual(content["scope"]["admission_sha256"], self.held()["held_admission"])
        self.assertEqual(content["scope"]["renderer_sha256"], RENDERER)
        self.assertTrue(all(row["transport_receipt_sha256"] == witness["return_sha256"]
                            and row["render"] == "PARTIAL" for row in content["observations"]))
        duplicate_output = io.BytesIO()
        self.assertEqual(run_one(self.root, **self.held(), from_renderer_fd=-1,
                                 to_renderer=duplicate_output, clock=lambda: WHEN), result)
        self.assertEqual(duplicate_output.getvalue(), b"")
        self.assertEqual(read_one(self.root, **self.held()), result)

    def test_eof_after_ready_held_without_new_requests(self):
        result, witness = self.pipe_round(lambda _: None)
        self.assertEqual(witness["state_before_return"], "HOLD_NO_REPLAY")
        self.assertEqual(result.status, "HOLD_NO_REPLAY")
        self.assertEqual(read_one(self.root, **self.held()).status, "HOLD_NO_REPLAY")
        self.document["request_id"] = "a-second-manual-id"
        out = io.BytesIO()
        self.assertEqual(run_one(self.root, **self.held(), from_renderer_fd=-1,
                                 to_renderer=out, clock=lambda: WHEN).status, "HOLD_PREDECESSOR")
        self.assertEqual(out.getvalue(), b"")

    def test_foreign_return_correlation_is_not_a_result(self):
        result, _ = self.pipe_round(lambda packet: _encoded({**packet, "correlation": "foreign"}))
        self.assertEqual(result.status, "HOLD_NO_REPLAY")
        self.assertIsNone(result.receipt)

    def test_wire_has_no_arbitrary_url_or_command_field(self):
        result, _ = self.pipe_round(lambda packet: _encoded({**packet, "url": "https://example.invalid/"}))
        self.assertEqual(result.status, "HOLD_NO_REPLAY")

    def test_bad_bound_pin_or_unknown_site_lacks_ready(self):
        out = io.BytesIO()
        for modified in ({"held_admission": "e"*64}, {"held_renderer": "e"*64}):
            self.assertEqual(run_one(self.root, **self.held(**modified), from_renderer_fd=-1,
                                     to_renderer=out, clock=lambda: WHEN).status, "HOLD_UNADMITTED")
        self.document["targets"][-1] = "unapproved-site"
        self.assertEqual(run_one(self.root, **self.held(), from_renderer_fd=-1,
                                 to_renderer=out, clock=lambda: WHEN).status, "HOLD_UNADMITTED")
        self.assertEqual(out.getvalue(), b"")

    def test_invalid_window_and_late_readback(self):
        deadline = datetime(2026, 1, 1, 0, 2, tzinfo=timezone.utc)
        out = io.BytesIO()
        self.assertEqual(run_one(self.root, **self.held(), from_renderer_fd=-1,
                                 to_renderer=out, clock=lambda: deadline).status, "HOLD_WINDOW")
        self.assertEqual(out.getvalue(), b"")
        self.assertEqual(read_one(self.root, **self.held()).status, "ABSENT")
