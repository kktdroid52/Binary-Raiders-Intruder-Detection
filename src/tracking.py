"""ByteTrack settings and our own record of each tracking ID."""
from dataclasses import dataclass


def write_tracker_config(path, confidence, low_conf, buffer):
    """A new ID needs `confidence`; an existing ID can survive on weaker boxes."""
    path.write_text(
        "tracker_type: bytetrack\n"
        f"track_high_thresh: {min(confidence, 0.5)}\n"
        f"track_low_thresh: {low_conf}\n"
        f"new_track_thresh: {confidence}\n"
        f"track_buffer: {buffer}\n"
        "match_thresh: 0.8\n"
        "fuse_score: True\n"
    )


@dataclass
class TrackRecord:
    track_id: int
    first_seen: float
    last_seen: float
    visible: bool = True

    @property
    def age(self):
        return self.last_seen - self.first_seen


class TrackRegistry:
    """One record per ID, so there are never duplicates."""

    def __init__(self, forget_after):
        self.forget_after = forget_after
        self.records = {}
        self.total_ids = 0

    def update(self, detections, now):
        """Update records and return messages about what changed."""
        events, seen = [], set()
        for det in detections:
            tid = det.track_id
            seen.add(tid)
            record = self.records.get(tid)
            if record is None:
                self.records[tid] = TrackRecord(tid, now, now)
                self.total_ids += 1
                events.append(f"ID {tid} started")
                continue
            if not record.visible:
                events.append(f"ID {tid} found again")
            record.last_seen, record.visible = now, True

        for tid, record in list(self.records.items()):
            if tid in seen:
                continue
            if record.visible:
                record.visible = False
                events.append(f"ID {tid} lost")
            if now - record.last_seen > self.forget_after:
                del self.records[tid]
                events.append(f"ID {tid} removed")
        return events

    @property
    def current_count(self):
        return sum(r.visible for r in self.records.values())

    @property
    def lost_count(self):
        return len(self.records) - self.current_count
