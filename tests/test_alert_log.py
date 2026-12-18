import csv
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from src.alert_log import FIELDS, AlertLogger
from src.monitor import ENTERED, LOITERING, Event


def event(track_id=1, kind=ENTERED, **extra):
    return Event(datetime(2026, 12, 15, 22, 15, 0), track_id, kind, **extra)


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


class AlertLogTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "logs" / "alerts.csv"

    def tearDown(self):
        self.dir.cleanup()

    def test_creates_file_with_header_and_row(self):
        logger = AlertLogger(self.path, 100, 2.0)
        self.assertTrue(logger.log(event(4, LOITERING, detail="Stayed", duration=30.24), 0))
        rows = read(self.path)
        self.assertEqual(rows[0], FIELDS)
        self.assertEqual(rows[1], ["2026-12-15T22:15:00", LOITERING, "4", "", "REVIEW",
                                   "Stayed", "30.2"])

    def test_header_written_only_once(self):
        AlertLogger(self.path, 100, 2.0).log(event(1), 0)
        AlertLogger(self.path, 100, 2.0).log(event(2), 0)
        rows = read(self.path)
        self.assertEqual(len(rows), 3)
        self.assertEqual(sum(row == FIELDS for row in rows), 1)

    def test_duplicates_are_skipped_until_window_passes(self):
        logger = AlertLogger(self.path, 100, 2.0)
        self.assertTrue(logger.log(event(1), 0.0))
        self.assertFalse(logger.log(event(1), 1.0))
        self.assertTrue(logger.log(event(2), 1.0))      # other ID is fine
        self.assertTrue(logger.log(event(1), 2.5))
        self.assertEqual(len(read(self.path)), 4)

    def test_old_rows_are_trimmed_at_startup(self):
        logger = AlertLogger(self.path, 100, 0.0)
        for i in range(10):
            logger.log(event(i), i)
        trimmed = AlertLogger(self.path, 3, 0.0)
        rows = read(self.path)
        self.assertEqual(rows[0], FIELDS)
        self.assertEqual([r[2] for r in rows[1:]], ["7", "8", "9"])
        self.assertEqual(trimmed.rows, 3)

    def test_zone_and_status_are_saved(self):
        logger = AlertLogger(self.path, 100, 2.0)
        logger.log(event(2, ENTERED, zone="Restricted Zone 2"), 0)
        row = dict(zip(FIELDS, read(self.path)[1]))
        self.assertEqual((row["zone"], row["status"]), ("Restricted Zone 2", "INFO"))

    def test_delete_and_clear_preserve_header_and_remaining_records(self):
        logger = AlertLogger(self.path, 100, 2.0)
        logger.log(event(1), 0)
        logger.log(event(2), 3)
        self.assertTrue(logger.delete_record(0))
        rows = read(self.path)
        self.assertEqual(rows[0], FIELDS)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][2], "2")
        self.assertEqual(logger.clear(), 1)
        self.assertEqual(read(self.path), [FIELDS])
        self.assertFalse(logger.delete_record(0))

    def test_same_event_in_two_zones_is_not_a_duplicate(self):
        logger = AlertLogger(self.path, 100, 2.0)
        self.assertTrue(logger.log(event(1, ENTERED, zone="Restricted Zone 1"), 0.0))
        self.assertTrue(logger.log(event(1, ENTERED, zone="Restricted Zone 2"), 0.5))
        self.assertFalse(logger.log(event(1, ENTERED, zone="Restricted Zone 2"), 1.0))

    LEGACY = (b"timestamp,event_type,track_id,description,duration_s\r\n"
              b"2026-12-14T10:00:00,LOITERING_REVIEW,3,Stayed,31.0\r\n"
              b"2026-12-14T10:05:00,ENTERED_RESTRICTED_ZONE,3,Entered,\r\n")

    def write_legacy(self, data):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(data)  # exact bytes: write_text() would change line endings

    def test_old_format_log_is_upgraded_without_inventing_zones(self):
        self.write_legacy(self.LEGACY)
        AlertLogger(self.path, 100, 2.0)
        rows = read(self.path)
        self.assertEqual(rows[0], FIELDS)
        self.assertEqual(rows[1], ["2026-12-14T10:00:00", LOITERING, "3", "", "", "Stayed", "31.0"])
        self.assertEqual(rows[2], ["2026-12-14T10:05:00", ENTERED, "3", "", "", "Entered", ""])
        self.assertEqual(len(rows), 3)
        backup = self.path.with_name("alerts_legacy_backup.csv")
        self.assertEqual(backup.read_bytes(), self.LEGACY)   # backup is the untouched original

    def test_old_log_with_windows_doubled_line_endings_keeps_every_event(self):
        """Regression: '\\r\\r\\n' endings (text-mode write on Windows) made blank rows."""
        doubled = self.LEGACY.replace(b"\r\n", b"\r\r\n")
        self.write_legacy(doubled)
        AlertLogger(self.path, 100, 2.0)
        rows = read(self.path)
        self.assertEqual([r[0] for r in rows[1:]], ["2026-12-14T10:00:00", "2026-12-14T10:05:00"])
        self.assertTrue(all(any(cell for cell in row) for row in rows))   # no empty rows
        self.assertEqual(rows[1][5:], ["Stayed", "31.0"])                  # values untouched
        self.assertEqual((rows[1][3], rows[1][4]), ("", ""))               # zone/status not invented
        self.assertEqual(self.path.with_name("alerts_legacy_backup.csv").read_bytes(), doubled)

    def test_write_errors_do_not_crash(self):
        logger = AlertLogger(self.path, 100, 2.0)
        with mock.patch("builtins.open", side_effect=PermissionError("locked")):
            self.assertFalse(logger.log(event(1), 0))
        self.assertTrue(logger.failed)
        self.assertTrue(logger.log(event(1), 5))        # recovers once the file is free
        self.assertFalse(logger.failed)

    def test_log_path_that_is_a_folder_does_not_crash(self):
        logger = AlertLogger(Path(self.dir.name), 100, 2.0)
        self.assertFalse(logger.log(event(1), 0))


if __name__ == "__main__":
    unittest.main()
