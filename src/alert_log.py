"""CSV alert log: small, no images, oldest rows dropped."""
import csv
import os
import shutil
from pathlib import Path

FIELDS = ["timestamp", "event_type", "track_id", "zone", "status", "description", "duration_s"]
LEGACY_FIELDS = ["timestamp", "event_type", "track_id", "description", "duration_s"]


class AlertLogger:
    def __init__(self, path, max_rows, duplicate_window, initialize=True):
        self.path = Path(path)
        self.max_rows = max_rows
        self.duplicate_window = duplicate_window
        self.rows = 0
        self.failed = False
        self._recent = {}
        if initialize:
            self._upgrade_legacy()
            self._trim()
        elif self.path.is_file():
            try:
                with open(self.path, newline="", encoding="utf-8") as f:
                    self.rows = max(0, sum(1 for _ in csv.reader(f)) - 1)
            except OSError as error:
                self._warn(error)

    def _warn(self, error):
        if not self.failed:  # one warning per failure streak, not one per frame
            print(f"[WARN] Alert log problem ({error}). Is the file open in another program?")
        self.failed = True

    def _upgrade_legacy(self):
        """Old 5-column logs get the new columns. Zone and status stay blank, never guessed."""
        try:
            if not self.path.exists() or self.path.stat().st_size == 0:
                return
            with open(self.path, newline="", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            if not rows or rows[0] == FIELDS:
                return
            if rows[0] != LEGACY_FIELDS:
                aside = self.path.with_name(f"{self.path.stem}_unrecognised{self.path.suffix}")
                os.replace(self.path, aside)
                print(f"[WARN] Alert log had an unknown format. Moved to {aside.name}.")
                return
            backup = self.path.with_name(f"{self.path.stem}_legacy_backup{self.path.suffix}")
            if not backup.exists():
                shutil.copy2(self.path, backup)
            upgraded = []
            for row in rows[1:]:
                if not any(cell.strip() for cell in row):  # blank line, not an event
                    continue
                row = (row + [""] * 5)[:5]
                upgraded.append([row[0], row[1], row[2], "", "", row[3], row[4]])
            temp = self.path.with_suffix(".tmp")
            with open(temp, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(FIELDS)
                writer.writerows(upgraded)
            os.replace(temp, self.path)
            print(f"[INFO] Upgraded old alert log ({len(upgraded)} rows). Backup: {backup.name}")
        except OSError as error:
            self._warn(error)

    def _trim(self):
        try:
            if not self.path.exists():
                return
            with open(self.path, newline="", encoding="utf-8") as f:
                data = list(csv.reader(f))[1:]
            self.rows = len(data)
            if len(data) > self.max_rows:
                keep = data[-self.max_rows:]
                temp = self.path.with_suffix(".tmp")
                with open(temp, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(FIELDS)
                    writer.writerows(keep)
                os.replace(temp, self.path)
                self.rows = len(keep)
        except OSError as error:
            self._warn(error)

    def log(self, event, now) -> bool:
        """Write one event. Returns False for duplicates and write errors."""
        key = (event.kind, event.track_id, event.zone)
        last = self._recent.get(key)
        if last is not None and now - last < self.duplicate_window:
            return False
        row = [
            event.time.isoformat(timespec="seconds"),
            event.kind,
            event.track_id,
            event.zone,
            event.status,
            event.detail or event.kind.replace("_", " ").title(),
            "" if event.duration is None else f"{event.duration:.1f}",
        ]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            is_new = not self.path.exists() or self.path.stat().st_size == 0
            with open(self.path, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                if is_new:
                    writer.writerow(FIELDS)
                writer.writerow(row)
        except OSError as error:
            self._warn(error)
            return False
        self.failed = False
        self._recent[key] = now
        self.rows += 1
        if self.rows > self.max_rows + 100:
            self._trim()
        return True

    def delete_record(self, record_id):
        """Delete one zero-based data record while preserving its CSV header."""
        if record_id < 0 or not self.path.is_file():
            return False
        try:
            with open(self.path, newline="", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            row_index = record_id + 1
            if not rows or row_index >= len(rows):
                return False
            del rows[row_index]
            self._replace_rows(rows)
            self.rows = len(rows) - 1
            self.failed = False
            return True
        except OSError as error:
            self._warn(error)
            raise

    def clear(self):
        """Remove all data records and retain the current header, if present."""
        try:
            header = FIELDS
            rows = []
            if self.path.exists() and self.path.stat().st_size:
                with open(self.path, newline="", encoding="utf-8") as f:
                    rows = list(csv.reader(f))
                if rows and rows[0]:
                    header = rows[0]
            deleted = max(0, len(rows) - 1)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._replace_rows([header])
            self.rows = 0
            self._recent.clear()
            self.failed = False
            return deleted
        except OSError as error:
            self._warn(error)
            raise

    def _replace_rows(self, rows):
        temp = self.path.with_suffix(".tmp")
        try:
            with open(temp, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows(rows)
            os.replace(temp, self.path)
        except OSError:
            temp.unlink(missing_ok=True)
            raise
