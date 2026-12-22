"""Fictional durable observations; no browser, AWM input or network."""
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from arvectum_os_ref.homepage_pilot_queue import Observation, Scope, consume, initialize, read, submit
from arvectum_os_ref.homepage_pilot_result import LinkedHomepage, MonitorReceipt, VisibleMainReceipt

START = "2026-01-01T00:02:00Z"
END = "2026-01-01T00:03:00Z"
M = MonitorReceipt("homepage-01", "2026-01-01T00:00:00Z", "2026-01-01T00:05:00Z",
                   "VERIFIED", 200, "a"*64)
V = VisibleMainReceipt("homepage-01", "2026-01-01T00:02:15Z", "MATCH", "COMPLETE", "b"*64)
LINKED = LinkedHomepage("homepage-01", M, V, "a"*64, "b"*64)
SCOPE = Scope("1"*64, "2"*64, "3"*64, ("homepage-01",))


class LinkedHomepageTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix="awm-homepage-pilot.")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        initialize(self.root)

    def drive(self, rows, scope=SCOPE):
        moments = iter(datetime.fromisoformat(x[:-1] + "+00:00") for x in (START, END))
        self.assertEqual(submit(self.root, "example-1", scope=scope).status, "PENDING")
        result = consume(self.root, "example-1", scope=scope, observer=lambda _: rows,
                         clock=lambda: next(moments))
        self.assertEqual(read(self.root, "example-1", scope=scope), result)
        return result

    def test_one_durable_outcome_keeps_distinct_clocks_and_pins(self):
        saved = self.drive((LINKED,))
        self.assertEqual(saved.status, "COMPLETED")
        wire = json.loads(saved.receipt)
        self.assertTrue(wire["schema"].endswith(":linked-result/1"))
        one, = wire["observations"]
        monitor, visual = one["monitor"], one["visible_main"]
        self.assertEqual((monitor["state"], monitor["http"], monitor["observed_utc"],
                          monitor["receipt_sha256"]), ("CURRENT", 200, M.observed_utc, "a"*64))
        self.assertEqual((visual["render"], visual["expected_text"], visual["observed_utc"],
                          visual["receipt_sha256"]), ("PAINTED", "MATCH", V.observed_utc, "b"*64))
        self.assertEqual(visual["scope"], "EXPECTED_MAIN_TEXT_ONLY")
        self.assertNotIn("http", visual)

    def test_expiry_does_not_borrow_visible_success(self):
        saved = self.drive((replace(LINKED, monitor=replace(M, valid_until_utc=END),
                                    visible_main=replace(V, completeness="LIMITED")),))
        one, = json.loads(saved.receipt)["observations"]
        self.assertEqual((one["monitor"]["state"], one["monitor"]["http"],
                          one["monitor"]["observed_http"]), ("STALE", None, 200))
        self.assertEqual((one["visible_main"]["expected_text"], one["visible_main"]["render"]),
                         ("MATCH", "PARTIAL"))

    def test_bad_or_missing_tls_never_implies_site_error_or_render(self):
        saved = self.drive((replace(LINKED, monitor=replace(M, tls="UNTRUSTED", http=None),
                                    visible_main=None, held_visible_sha256=None),))
        one, = json.loads(saved.receipt)["observations"]
        self.assertEqual((one["monitor"]["tls"], one["monitor"]["http"]), ("UNTRUSTED", None))
        self.assertEqual(one["visible_main"]["render"], "UNKNOWN")
        self.assertNotIn("observed_utc",one["visible_main"])

    def test_distinct_pins_are_not_optional_when_sources_exist(self):
        saved = self.drive((replace(LINKED, visible_main=replace(V,sha256=M.sha256),
                                    held_visible_sha256=M.sha256),))
        self.assertEqual(saved.status, "HOLD_NO_REPLAY")
        self.assertEqual(submit(self.root,"example-2",scope=SCOPE).status,"HOLD_PREDECESSOR")

    def test_old_selenium_receipt_cannot_be_current(self):
        saved = self.drive((replace(LINKED, visible_main=replace(V,observed_utc=M.observed_utc)),))
        self.assertEqual(saved.status, "HOLD_NO_REPLAY")

    def test_do_not_mix_wire_rows(self):
        scope = replace(SCOPE,targets=("homepage-01","homepage-02"))
        old = Observation("homepage-02", START, "UNKNOWN", None, "UNKNOWN", "c"*64)
        self.assertEqual(self.drive((LINKED,old),scope).status,"HOLD_NO_REPLAY")

    def test_committed_browser_http_remains_distinct_from_stale_stock_and_tls(self):
        visual = replace(V, navigation_http=200,
                         navigation_source="CHROMEDRIVER_COMMITTED_DOCUMENT")
        saved = self.drive((replace(LINKED, monitor=replace(M, valid_until_utc=END),
                                     visible_main=visual),))
        self.assertEqual(saved.status, "COMPLETED")
        row, = json.loads(saved.receipt)["observations"]
        self.assertEqual((row["monitor"]["http"], row["monitor"]["observed_http"],
                          row["monitor"]["tls"]), (None, 200, "UNKNOWN"))
        self.assertEqual((row["visible_main"]["navigation_http"], row["visible_main"]["navigation_source"]),
                         (200, "CHROMEDRIVER_COMMITTED_DOCUMENT"))
        from arvectum_os_ref.homepage_pilot_result import project_linked
        for malformed in (replace(visual, navigation_http=True), replace(visual, navigation_source=None),
                          replace(visual, navigation_http=None), replace(visual, navigation_http=600)):
            with self.assertRaises(ValueError):
                project_linked(replace(LINKED, visible_main=malformed), LINKED.target, START, END)
