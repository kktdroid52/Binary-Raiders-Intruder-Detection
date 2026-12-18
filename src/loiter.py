"""Loitering timers: one per tracking ID, one alert per continuous stay."""
from dataclasses import dataclass
from datetime import datetime

from src.monitor import LOITERING, Event
from src.zones import zone_name


@dataclass
class _Timer:
    start: float
    last_in: float
    alerted: bool = False


class LoiterTracker:
    def __init__(self, seconds, grace):
        self.seconds = seconds
        self.grace = grace
        self.timers = {}

    def update(self, detections, states, now, wall=None, zone_names=None):
        """`states` is ZoneMonitor.states, `now` is a steady clock in seconds."""
        events = []
        for det in detections:
            state = states.get(det.track_id)
            # Feet hidden means position unknown: leave the timer alone.
            if state is None or state.feet_hidden:
                continue
            # Inside a restricted zone the entry alert already applies.
            if not state.near or state.inside:
                continue
            timer = self.timers.get(det.track_id)
            if timer is None:
                timer = self.timers[det.track_id] = _Timer(now, now)
            timer.last_in = now
            if not timer.alerted and now - timer.start >= self.seconds:
                timer.alerted = True
                duration = now - timer.start
                events.append(Event(wall or datetime.now(), det.track_id, LOITERING,
                                    "Stayed in monitoring zone", duration,
                                    zone_name("monitoring", state.near_zone, zone_names)
                                    if state.near_zone is not None else ""))
        # Reset timers whose person has been away longer than the grace period.
        for track_id, timer in list(self.timers.items()):
            if now - timer.last_in > self.grace:
                del self.timers[track_id]
        return events

    def elapsed(self, track_id, now):
        timer = self.timers.get(track_id)
        return None if timer is None else now - timer.start
