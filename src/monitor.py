"""Turns foot positions into zone states and entry/exit events."""
from collections import deque
from dataclasses import dataclass
from datetime import datetime

from src.zones import foot_point, signed_distance, zone_name

ENTERED = "ENTERED_RESTRICTED_ZONE"
EXITED = "EXITED_RESTRICTED_ZONE"
LOITERING = "LOITERING_REVIEW"
BLOCKED = "BLOCKED_HOURS_ENTRY"


REVIEW_KINDS = {LOITERING, BLOCKED}  # everything else is INFO


def status_for(kind):
    """INFO = something happened. REVIEW = a person should look at it."""
    return "REVIEW" if kind in REVIEW_KINDS else "INFO"


@dataclass
class Event:
    time: datetime
    track_id: int
    kind: str
    detail: str = ""        # short description, also saved in the log
    duration: float = None  # seconds, when relevant
    zone: str = ""          # e.g. "Restricted Zone 1"

    @property
    def status(self):
        return status_for(self.kind)

    def __str__(self):
        stamp, tag = f"{self.time:%H:%M:%S}", f"[{self.status}]"
        where = f" | Zone: {self.zone}" if self.zone else ""
        if self.kind == LOITERING:
            return (f"{stamp} {tag} {self.kind} | ID: {self.track_id}"
                    f" | Duration: {self.duration:.1f} seconds{where}")
        if self.kind == BLOCKED:
            return f"{stamp} {tag} {self.kind} | ID: {self.track_id} | Time: {stamp}{where}"
        text = self.kind.replace("_", " ")
        return f"{stamp} {tag} Track ID {self.track_id} {text}{where}"

    @property
    def banner(self):
        if self.kind == LOITERING:
            return f"REVIEW: ID {self.track_id} stayed in monitoring zone {self.duration:.0f}s"
        if self.kind == BLOCKED:
            return f"REVIEW: ID {self.track_id} entered during blocked hours"
        return f"ID {self.track_id}: {self.kind.replace('_', ' ').lower()}"


@dataclass
class ZoneState:
    inside: bool = None     # confirmed state, None until first confirmed
    pending: bool = None
    count: int = 0
    near: bool = False
    feet_hidden: bool = False
    near_zone: int = None   # index of the monitoring zone the person is in
    zone: int = None        # index of the restricted zone last entered

    @property
    def label(self):
        if self.feet_hidden:
            text = "FEET HIDDEN"
            return f"{text} (was inside)" if self.inside else text
        if self.inside is None:
            return "CHECKING"
        if self.inside:
            return "INSIDE"
        return "MONITORING" if self.near else "OUTSIDE"


class ZoneMonitor:
    def __init__(self, edge_margin, confirm_frames, feet_hidden_px):
        self.edge_margin = edge_margin
        self.confirm_frames = confirm_frames
        self.feet_hidden_px = feet_hidden_px
        self.states = {}
        self.history = deque(maxlen=200)  # in memory only until Milestone 5

    def update(self, detections, restricted, monitoring, frame_height, known_ids, wall=None,
               zone_names=None):
        events = []
        stamp = wall or datetime.now()
        # Forget only IDs the tracker registry has also forgotten.
        self.states = {i: s for i, s in self.states.items() if i in known_ids}
        for det in detections:
            state = self.states.setdefault(det.track_id, ZoneState())
            state.feet_hidden = det.box[3] >= frame_height - self.feet_hidden_px
            if state.feet_hidden:  # position unreliable, keep the old state
                state.pending, state.count = None, 0
                continue
            point = foot_point(det.box)
            distances = [signed_distance(p, point) for p in restricted]
            near_distances = [signed_distance(p, point) for p in monitoring]
            state.near = any(d >= 0 for d in near_distances)
            state.near_zone = near_distances.index(max(near_distances)) if state.near else None
            if not distances:
                state.inside, state.zone = False, None
                state.pending, state.count = None, 0
                continue
            distance = max(distances)
            if abs(distance) < self.edge_margin:  # on the line: do not flicker
                state.pending, state.count = None, 0
                continue
            seen = distance > 0
            if seen == state.inside:
                state.pending, state.count = None, 0
                continue
            state.count = state.count + 1 if seen == state.pending else 1
            state.pending = seen
            if state.count < self.confirm_frames:
                continue
            first_time = state.inside is None
            if seen:
                state.zone = distances.index(distance)  # the zone just entered
            state.inside, state.pending, state.count = seen, None, 0
            if not first_time:  # a brand-new ID never counts as a crossing
                name = zone_name("restricted", state.zone, zone_names) if state.zone is not None else ""
                event = Event(stamp, det.track_id, ENTERED if seen else EXITED, zone=name)
                self.history.append(event)
                events.append(event)
        return events
