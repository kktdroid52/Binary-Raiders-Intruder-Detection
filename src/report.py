"""Excel incident report built from the real alert log (never from made-up rows)."""
import csv
import os
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.monitor import ENTERED, EXITED, BLOCKED, LOITERING, status_for

NOT_RECORDED = "Not recorded"
EVENT_LABELS = {
    ENTERED: "Restricted Zone Entry",
    EXITED: "Restricted Zone Exit",
    LOITERING: "Loitering Review",
    BLOCKED: "Blocked-Hours Entry",
}
HEADERS = ["Serial Number", "Date", "Time", "Timestamp", "Tracking ID", "Event Type",
           "Zone", "Event Status", "Duration (s)", "Description"]
WIDTHS = [14, 13, 11, 21, 13, 26, 22, 14, 14, 52]

NAVY, ICE = "0B1E3F", "E7F1FF"
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
REVIEW_FILL = PatternFill("solid", fgColor="FFE8A3")
INFO_FILL = PatternFill("solid", fgColor=ICE)
THIN = Border(*(Side(style="thin", color="C9D3E3"),) * 4)


class ReportError(Exception):
    """Something the person can fix or should know. The message is safe to show."""


class NoEventsError(ReportError):
    pass


@dataclass
class EventRow:
    timestamp: datetime
    event_type: str
    track_id: int
    zone: str
    status: str
    description: str
    duration: float = None
    record_id: int = 0


def read_events(path):
    """Return (events, skipped_row_count). Handles old and new log formats."""
    path = Path(path)
    if not path.exists():
        return [], 0
    events, skipped = [], 0
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for record_id, row in enumerate(csv.DictReader(f)):
                try:
                    kind = row["event_type"].strip()
                    events.append(EventRow(
                        datetime.fromisoformat(row["timestamp"]),
                        kind,
                        int(row["track_id"]),
                        (row.get("zone") or "").strip(),
                        (row.get("status") or "").strip() or status_for(kind),
                        (row.get("description") or "").strip(),
                        float(row["duration_s"]) if (row.get("duration_s") or "").strip() else None,
                        record_id,
                    ))
                except (KeyError, ValueError, AttributeError):
                    skipped += 1
    except OSError as error:
        raise ReportError(f"Could not read the alert log ({error}).")
    events.sort(key=lambda e: e.timestamp)
    return events, skipped


def filter_events(events, start=None, end=None, event_types=None):
    """start/end are dates, both included. event_types holds raw codes such as LOITERING_REVIEW."""
    wanted = set(event_types) if event_types else None
    return [
        e for e in events
        if (start is None or e.timestamp.date() >= start)
        and (end is None or e.timestamp.date() <= end)
        and (wanted is None or e.event_type in wanted)
    ]


def _label(kind):
    return EVENT_LABELS.get(kind, kind.replace("_", " ").title())


def _describe_filters(start, end, event_types):
    period = "All dates"
    if start or end:
        period = f"{start or 'start'} to {end or 'latest'}"
    kinds = ", ".join(_label(k) for k in sorted(event_types)) if event_types else "All event types"
    return period, kinds


def build_workbook(events, generated_at, source_name, start=None, end=None, event_types=None):
    wb = Workbook()
    summary, sheet = wb.active, wb.create_sheet("Events")
    summary.title = "Summary"

    sheet.append(HEADERS)
    for number, e in enumerate(events, 1):
        sheet.append([number, e.timestamp.date(), e.timestamp.time().replace(microsecond=0),
                      e.timestamp, e.track_id, _label(e.event_type), e.zone or NOT_RECORDED,
                      e.status, e.duration, e.description])
    last = len(events) + 1
    for col, (head, width) in enumerate(zip(HEADERS, WIDTHS), 1):
        cell = sheet.cell(1, col)
        cell.fill, cell.border = HEADER_FILL, THIN
        cell.font = Font(bold=True, color="FFFFFF", name="Calibri", size=11)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        sheet.column_dimensions[get_column_letter(col)].width = width
    sheet.row_dimensions[1].height = 24
    for row in range(2, last + 1):
        for col in range(1, len(HEADERS) + 1):
            cell = sheet.cell(row, col)
            cell.border = THIN
            cell.alignment = Alignment(vertical="center",
                                       horizontal="center" if col in (1, 2, 3, 4, 5, 8, 9) else "left")
        sheet.cell(row, 2).number_format = "yyyy-mm-dd"
        sheet.cell(row, 3).number_format = "hh:mm:ss"
        sheet.cell(row, 4).number_format = "yyyy-mm-dd hh:mm:ss"
        sheet.cell(row, 9).number_format = "0.0"
        status = sheet.cell(row, 8)
        status.fill = REVIEW_FILL if status.value == "REVIEW" else INFO_FILL
        status.font = Font(bold=True)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{last}"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = "1:1"

    period, kinds = _describe_filters(start, end, event_types)
    by_type = Counter(e.event_type for e in events)
    by_status = Counter(e.status for e in events)
    rows = [
        ("Binary Raiders - Intruder Detector", None),
        ("Event Report", None),
        (None, None),
        ("Report generated", generated_at.strftime("%Y-%m-%d %H:%M:%S")),
        ("Source log", source_name),
        ("Date filter", period),
        ("Event type filter", kinds),
        ("First event", events[0].timestamp.strftime("%Y-%m-%d %H:%M:%S")),
        ("Last event", events[-1].timestamp.strftime("%Y-%m-%d %H:%M:%S")),
        ("Total events", len(events)),
        ("Distinct tracking IDs", len({e.track_id for e in events})),
        (None, None),
        ("Events by status", None),
        *[(s, by_status[s]) for s in ("INFO", "REVIEW") if by_status[s]],
        (None, None),
        ("Events by type", None),
        *[(_label(k), by_type[k]) for k in sorted(by_type)],
        (None, None),
        ("Notes", None),
        ("Tracking IDs are temporary session numbers, not identities of people.", None),
        ("REVIEW events are indicators for a human to check, not proof of wrongdoing.", None),
        (f"'{NOT_RECORDED}' means the log was created before zone names were recorded.", None),
    ]
    for row in rows:
        summary.append(list(row))
    summary.column_dimensions["A"].width = 34
    summary.column_dimensions["B"].width = 40
    summary["A1"].font = Font(bold=True, size=16, color=NAVY)
    summary["A2"].font = Font(size=12, color="4A5B78")
    for row in summary.iter_rows(min_row=4):
        label = row[0]
        if label.value in ("Events by status", "Events by type", "Notes"):
            label.font = Font(bold=True, color="FFFFFF")
            label.fill = HEADER_FILL
            row[1].fill = HEADER_FILL
        elif row[1].value is not None:
            label.font = Font(bold=True)
            row[1].alignment = Alignment(horizontal="left")
    return wb


def export_report(log_path, out_dir, start=None, end=None, event_types=None, generated_at=None):
    """Write an .xlsx and return its path. Raises NoEventsError instead of writing an empty file."""
    generated_at = generated_at or datetime.now()
    all_events, _ = read_events(log_path)
    if not all_events:
        raise NoEventsError("The alert log has no events yet, so there is nothing to export.")
    events = filter_events(all_events, start, end, event_types)
    if not events:
        raise NoEventsError("No events match the selected filters. Try a wider date range "
                            "or more event types.")
    workbook = build_workbook(events, generated_at, Path(log_path).name, start, end, event_types)
    out_dir = Path(out_dir)
    target = out_dir / f"binary_raiders_report_{generated_at:%Y%m%d_%H%M%S}.xlsx"
    temp = target.with_suffix(".tmp")
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        workbook.save(temp)
        os.replace(temp, target)
    except OSError as error:
        temp.unlink(missing_ok=True)
        raise ReportError(f"Could not save the report to {target} ({error}). "
                          "Close the file if it is open in Excel and try again.")
    return target
