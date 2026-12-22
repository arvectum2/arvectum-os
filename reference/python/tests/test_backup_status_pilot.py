from dataclasses import replace
from hashlib import sha256
import unittest

from arvectum_os_ref.backup_status_pilot import Fact, _masked, project_backup_status

NOW = "2032-01-12T00:00:00Z"
PIN = "a" * 64


def pins(facts):
    return tuple(sha256(_masked(fact)).hexdigest() for fact in facts)


class BackupStatusPilotTests(unittest.TestCase):
    def test_two_existing_history_shapes_and_absent_sites(self):
        owned = "homepage-01"
        museum = "homepage-05"
        own = tuple(Fact(owned, kind, "UTC", f"2032-01-10T00:0{n}:00Z", PIN)
                    for n, kind in enumerate(("CAPTURE_FILES", "VERIFIED_FILES_READBACK", "ISOLATED_FILES_ONLY")))
        pav = (Fact(museum, "PAIR_PRESENT", "PROVIDER_LABEL", "09.01.2032 10:35", PIN),
               Fact(museum, "VERIFIED_DB_INTEGRITY", "UTC", "2032-01-10T06:00:00Z", PIN),
               Fact(museum, "ISOLATED_HOMEPAGE_ONLY", "DATE_ONLY", "2032-01-11", PIN))
        a, b = (project_backup_status(t, NOW, rows, pins(rows)) for t, rows in ((owned, own), (museum, pav)))
        self.assertEqual(a["history"]["capture"]["kind"], "CAPTURE_FILES")
        self.assertIsNone(a["history"]["db_integrity"])
        self.assertEqual(a["history"]["files_readback"]["when"], "2032-01-10T00:01:00Z")
        self.assertEqual(a["history"]["restore"]["kind"], "ISOLATED_FILES_ONLY")
        self.assertEqual(b["history"]["capture"]["when"], "09.01.2032 10:35")
        self.assertEqual(b["history"]["capture"]["clock"], "PROVIDER_LABEL")
        self.assertEqual(b["history"]["db_integrity"]["kind"], "VERIFIED_DB_INTEGRITY")
        self.assertIsNone(b["history"]["files_readback"])
        self.assertEqual(b["history"]["restore"]["kind"], "ISOLATED_HOMEPAGE_ONLY")
        for r in (a, b, *(project_backup_status(f"homepage-{n:02}", NOW) for n in range(2, 5))):
            self.assertEqual((r["current_backup"], r["current_restore"]), ("UNKNOWN", "UNKNOWN"))
            if r["target"] not in (owned, museum):
                self.assertFalse(any(r["history"].values()))

    def test_wrong_pin_future_partial_or_duplicates_do_not_create_a_copy(self):
        f = Fact("homepage-05", "CAPTURE_FILES", "UTC", "2032-01-09T00:00:00Z", PIN)
        no_capture = (Fact(f.target, "VERIFIED_DB_INTEGRITY", "UTC", f.when, PIN),)
        self.assertIsNone(project_backup_status(f.target, NOW, no_capture, pins(no_capture))["history"]["capture"])
        candidates = [(replace(f, target="homepage-03"),), (replace(f, kind="IN_PROGRESS"),),
                      (replace(f, when="2032-01-13T00:01:00Z"),), (f, f)]
        for bad in candidates:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                project_backup_status(f.target, NOW, bad, pins(bad))
        with self.assertRaises(ValueError):
            project_backup_status(f.target, NOW, (replace(f, when="2032-01-09T00:01:00Z"),), pins((f,)))


if __name__ == "__main__":
    unittest.main()
