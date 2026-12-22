from hashlib import sha256
import unittest

from arvectum_os_ref.backup_status_pilot import Fact, PinnedHistory, _masked, project_backup_batch


class BackupBatchTests(unittest.TestCase):
    def test_history_does_not_fill_other_targets_or_make_current(self):
        now = "2032-01-12T00:00:00Z"
        db = Fact("homepage-05", "VERIFIED_DB_INTEGRITY", "UTC", "2032-01-10T06:00:00Z", "1"*64)
        one = PinnedHistory(db.target, (db,), (sha256(_masked(db)).hexdigest(),))
        result = project_backup_batch(now, (one,))
        self.assertEqual(len(result["results"]), 5)
        self.assertEqual([x["source_state"] for x in result["results"]], ["UNKNOWN"]*4+["HISTORY_ONLY"])
        db_row=result["results"][-1]
        self.assertEqual(db_row["history"]["db_integrity"]["when"], db.when)
        self.assertIsNone(db_row["history"]["capture"])
        self.assertEqual(db_row["current_backup"], "UNKNOWN")
        with self.assertRaises(ValueError):
            project_backup_batch(now, (one, one))
