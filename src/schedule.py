"""Blocked hours: local-time windows, including ones that cross midnight."""
import json
import os
from datetime import datetime
from pathlib import Path

from src.monitor import BLOCKED, ENTERED, Event


def parse_clock(text):
    try:
        return datetime.strptime(text.strip(), "%H:%M").time()
    except ValueError:
        raise ValueError(f"Bad time '{text}'. Use 24-hour HH:MM, for example 22:30.")


class BlockedHours:
    def __init__(self, start, end, enabled=True):
        self.enabled = enabled
        self.start, self.end = parse_clock(start), parse_clock(end)
        if self.start == self.end:
            raise ValueError("Blocked hours start and end must be different.")

    def is_blocked(self, moment) -> bool:
        """Start is included, end is not. `moment` is a datetime or a time."""
        if not self.enabled:
            return False
        t = moment.time() if isinstance(moment, datetime) else moment
        if self.start < self.end:
            return self.start <= t < self.end
        return t >= self.start or t < self.end


def build_blocked_hours(enabled, start, end, override=None):
    """`override` is the --blocked-hours text, such as 22:00-06:00."""
    if override:
        parts = override.split("-")
        if len(parts) != 2:
            raise ValueError("--blocked-hours must look like 22:00-06:00")
        return BlockedHours(parts[0], parts[1], True)
    return BlockedHours(start, end, enabled)


def load_blocked_hours_settings(path, default_enabled, default_start, default_end):
    path = Path(path)
    if not path.exists():
        return {"enabled": default_enabled, "start": default_start, "end": default_end}
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as error:
        raise ValueError(f"Could not read blocked-hours settings ({error}).")
    if (not isinstance(settings, dict) or set(settings) != {"enabled", "start", "end"}
            or not isinstance(settings["enabled"], bool)
            or not isinstance(settings["start"], str)
            or not isinstance(settings["end"], str)):
        raise ValueError("Blocked-hours settings must contain enabled, start, and end values.")
    BlockedHours(settings["start"], settings["end"], settings["enabled"])
    return settings


def save_blocked_hours_settings(path, settings):
    if (not isinstance(settings, dict) or set(settings) != {"enabled", "start", "end"}
            or not isinstance(settings["enabled"], bool)
            or not isinstance(settings["start"], str)
            or not isinstance(settings["end"], str)):
        raise ValueError("Blocked-hours settings must contain enabled, start, and end values.")
    BlockedHours(settings["start"], settings["end"], settings["enabled"])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    try:
        temp.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
    return dict(settings)


def blocked_hours_events(events, blocked):
    """One separate event for each confirmed restricted-zone entry during blocked hours."""
    return [
        Event(e.time, e.track_id, BLOCKED,
              f"Restricted-zone entry during blocked hours at {e.time:%H:%M:%S}",
              zone=e.zone)
        for e in events
        if e.kind == ENTERED and blocked.is_blocked(e.time)
    ]
