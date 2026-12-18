import unittest
from datetime import datetime
from types import SimpleNamespace

import numpy as np

from src.loiter import LoiterTracker
from src.monitor import (BLOCKED, ENTERED, EXITED, LOITERING, Event, ZoneMonitor, ZoneState,
                         status_for)
from src.schedule import BlockedHours, blocked_hours_events
from src.zones import zone_name

# Two restricted zones side by side and two monitoring strips.
R1 = np.array([(100, 200), (300, 200), (300, 600), (100, 600)], np.int32)
R2 = np.array([(500, 200), (700, 200), (700, 600), (500, 600)], np.int32)
M1 = np.array([(300, 200), (400, 200), (400, 600), (300, 600)], np.int32)
M2 = np.array([(700, 200), (800, 200), (800, 600), (700, 600)], np.int32)


def person(x, track_id=1):
    return SimpleNamespace(track_id=track_id, box=(x - 40, 100, x + 40, 450))


class ZoneNameTests(unittest.TestCase):
    def setUp(self):
        self.monitor = ZoneMonitor(10, 3, 5)

    def frames(self, x, count=5):
        events = []
        for _ in range(count):
            events += self.monitor.update([person(x)], [R1, R2], [M1, M2], 720, {1})
        return events

    def test_names_follow_position(self):
        self.assertEqual(zone_name("restricted", 0), "Restricted Zone 1")
        self.assertEqual(zone_name("monitoring", 1), "Monitoring Zone 2")

    def test_entry_and_exit_name_the_right_restricted_zone(self):
        self.frames(900)                                   # outside everything
        enter = self.frames(600)                           # inside zone 2
        self.assertEqual([(e.kind, e.zone) for e in enter], [(ENTERED, "Restricted Zone 2")])
        leave = self.frames(900)
        self.assertEqual([(e.kind, e.zone) for e in leave], [(EXITED, "Restricted Zone 2")])
        enter_first = self.frames(200)
        self.assertEqual(enter_first[0].zone, "Restricted Zone 1")

    def test_loitering_names_the_monitoring_zone(self):
        tracker, found = LoiterTracker(5.0, 3.0), []
        self.frames(750)                                   # inside monitoring zone 2
        states = self.monitor.states
        for step in range(0, 80):
            found += tracker.update([person(750)], states, step * 0.1)
        self.assertEqual([(e.kind, e.zone) for e in found], [(LOITERING, "Monitoring Zone 2")])

    def test_custom_names_are_used_for_crossing_and_loiter_events(self):
        labels = {"restricted": ["Loading Bay", "North Door"],
                  "monitoring": ["Lobby Strip", "Rear Walkway"]}
        for _ in range(5):
            self.monitor.update([person(900)], [R1, R2], [M1, M2], 720, {1},
                                zone_names=labels)
        crossings = []
        for _ in range(5):
            crossings += self.monitor.update([person(200)], [R1, R2], [M1, M2], 720, {1},
                                             zone_names=labels)
        self.assertEqual(crossings[0].zone, "Loading Bay")

        state = ZoneState(inside=False, near=True, near_zone=1)
        loiter = LoiterTracker(1.0, 3.0)
        person_in_zone = person(750)
        loiter.update([person_in_zone], {1: state}, 0, zone_names=labels)
        alert = loiter.update([person_in_zone], {1: state}, 1, zone_names=labels)
        self.assertEqual(alert[0].zone, "Rear Walkway")

    def test_blocked_hours_event_keeps_the_zone(self):
        entry = Event(datetime(2026, 12, 15, 23, 0), 4, ENTERED, zone="Restricted Zone 1")
        found = blocked_hours_events([entry], BlockedHours("22:00", "06:00"))
        self.assertEqual((found[0].kind, found[0].zone), (BLOCKED, "Restricted Zone 1"))

    def test_status_labels(self):
        self.assertEqual([status_for(k) for k in (ENTERED, EXITED, LOITERING, BLOCKED)],
                         ["INFO", "INFO", "REVIEW", "REVIEW"])
        text = str(Event(datetime(2026, 12, 15, 23, 0, 5), 3, ENTERED, zone="Restricted Zone 1"))
        self.assertIn("[INFO]", text)
        self.assertIn("Restricted Zone 1", text)

    def test_old_style_calls_still_work(self):
        """Zones may be unnamed: no zone info means an empty name, not a crash."""
        self.assertEqual(ZoneState().near_zone, None)
        self.assertEqual(Event(datetime.now(), 1, ENTERED).zone, "")


if __name__ == "__main__":
    unittest.main()
