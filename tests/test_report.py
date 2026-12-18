import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from openpyxl import load_workbook

from src.alert_log import FIELDS, LEGACY_FIELDS
from src.report import (HEADERS, NOT_RECORDED, NoEventsError, ReportError, export_report,
                        filter_events, read_events)
from tools import export_report as cli

ROWS = [
    ["2026-12-14T09:00:00", "ENTERED_RESTRICTED_ZONE", "1", "Restricted Zone 1", "INFO", "Entered", ""],
    ["2026-12-14T09:00:40", "EXITED_RESTRICTED_ZONE", "1", "Restricted Zone 1", "INFO", "Exited", ""],
    ["2026-12-15T22:15:00", "LOITERING_REVIEW", "4", "Monitoring Zone 1", "REVIEW", "Stayed", "31.2"],
    ["2026-12-15T23:05:30", "BLOCKED_HOURS_ENTRY", "5", "Restricted Zone 2", "REVIEW", "Night entry", ""],
]


def write_log(path, rows, header=FIELDS):
    import csv
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.log = self.root / "logs" / "alerts.csv"
        self.out = self.root / "reports"

    def tearDown(self):
        self.dir.cleanup()

    def export(self, **kwargs):
        return export_report(self.log, self.out, generated_at=datetime(2026, 12, 16, 8, 30, 0),
                             **kwargs)

    def test_read_and_filter(self):
        write_log(self.log, ROWS)
        events, skipped = read_events(self.log)
        self.assertEqual((len(events), skipped), (4, 0))
        self.assertEqual(len(filter_events(events, date(2026, 12, 15))), 2)
        self.assertEqual(len(filter_events(events, end=date(2026, 12, 14))), 2)
        self.assertEqual(len(filter_events(events, event_types=["LOITERING_REVIEW"])), 1)
        both = filter_events(events, date(2026, 12, 15), date(2026, 12, 15), ["BLOCKED_HOURS_ENTRY"])
        self.assertEqual([e.track_id for e in both], [5])

    def test_workbook_columns_and_values(self):
        write_log(self.log, ROWS)
        path = self.export()
        self.assertEqual(path.suffix, ".xlsx")
        book = load_workbook(path)
        self.assertEqual(book.sheetnames, ["Summary", "Events"])
        sheet = book["Events"]
        self.assertEqual([c.value for c in sheet[1]], HEADERS)
        rows = list(sheet.iter_rows(min_row=2, values_only=True))
        self.assertEqual(len(rows), 4)
        self.assertEqual([r[0] for r in rows], [1, 2, 3, 4])
        third = rows[2]
        self.assertEqual(third[1], datetime(2026, 12, 15))
        self.assertEqual(third[2].strftime("%H:%M:%S"), "22:15:00")
        self.assertEqual(third[3], datetime(2026, 12, 15, 22, 15))
        self.assertEqual(third[4:9], (4, "Loitering Review", "Monitoring Zone 1", "REVIEW", 31.2))
        self.assertIsNone(rows[0][8])                       # no duration, left blank
        self.assertEqual(sheet.freeze_panes, "A2")
        self.assertEqual(sheet.auto_filter.ref, "A1:J5")

    def test_summary_counts_come_from_the_rows(self):
        write_log(self.log, ROWS)
        summary = load_workbook(self.export())["Summary"]
        cells = {r[0]: r[1] for r in summary.iter_rows(values_only=True) if r[0]}
        self.assertEqual(cells["Report generated"], "2026-12-16 08:30:00")
        self.assertEqual(cells["Total events"], 4)
        self.assertEqual((cells["INFO"], cells["REVIEW"]), (2, 2))
        self.assertEqual(cells["Restricted Zone Entry"], 1)
        self.assertEqual(cells["Distinct tracking IDs"], 3)

    def test_filtered_export_contains_only_matching_rows(self):
        write_log(self.log, ROWS)
        sheet = load_workbook(self.export(start=date(2026, 12, 15)))["Events"]
        self.assertEqual([r[4] for r in sheet.iter_rows(min_row=2, values_only=True)], [4, 5])

    def test_missing_empty_and_unmatched_logs_create_no_file(self):
        with self.assertRaises(NoEventsError):               # no file at all
            self.export()
        write_log(self.log, [])                              # header only
        with self.assertRaises(NoEventsError):
            self.export()
        write_log(self.log, ROWS)
        with self.assertRaisesRegex(NoEventsError, "filters"):
            self.export(start=date(2027, 1, 1))
        self.assertFalse(self.out.exists() and any(self.out.iterdir()))

    def test_old_log_keeps_rows_and_marks_zone_not_recorded(self):
        write_log(self.log, [["2026-12-14T10:00:00", "LOITERING_REVIEW", "3", "Stayed", "31.0"]],
                  header=LEGACY_FIELDS)
        row = list(load_workbook(self.export())["Events"].iter_rows(min_row=2, values_only=True))[0]
        self.assertEqual((row[4], row[6], row[7], row[8]), (3, NOT_RECORDED, "REVIEW", 31.0))

    def test_bad_rows_are_skipped_and_counted_not_exported(self):
        write_log(self.log, ROWS + [["not a time", "LOITERING_REVIEW", "9", "", "", "", ""],
                                    ["2026-12-15T10:00:00", "LOITERING_REVIEW", "x", "", "", "", ""]])
        events, skipped = read_events(self.log)
        self.assertEqual((len(events), skipped), (4, 2))

    def test_save_failure_gives_a_friendly_error_and_no_partial_file(self):
        write_log(self.log, ROWS)
        with mock.patch("os.replace", side_effect=PermissionError("locked")):
            with self.assertRaisesRegex(ReportError, "Excel"):
                self.export()
        self.assertEqual(list(self.out.glob("*")), [])

    def test_command_line_tool(self):
        write_log(self.log, ROWS)
        args = ["--log", str(self.log), "--out-dir", str(self.out)]
        self.assertEqual(cli.main(args + ["--types", "LOITERING_REVIEW"]), 0)
        self.assertEqual(len(list(self.out.glob("*.xlsx"))), 1)
        self.assertEqual(cli.main(args + ["--from", "2030-01-01"]), 1)


if __name__ == "__main__":
    unittest.main()
