import unittest
from datetime import datetime
from types import SimpleNamespace

from src.clock import LiveClock, VideoClock, parse_clock_arg
from src.loiter import LoiterTracker
from src.monitor import ENTERED, LOITERING, ZoneMonitor, ZoneState
from src.schedule import BlockedHours, blocked_hours_events

import numpy as np

RESTRICTED = np.array([(500, 200), (900, 200), (900, 700), (500, 700)], np.int32)
NEAR = np.array([(300, 200), (500, 200), (500, 700), (300, 700)], np.int32)


class ClockTests(unittest.TestCase):
    def test_video_clock_follows_frames_not_processing_speed(self):
        clock = VideoClock(25.0, datetime(2026, 12, 15, 23, 15, 0))
        clock.update(0)
        self.assertEqual((clock.now, clock.wall.second), (0.0, 0))
        clock.update(750)  # 30 s of video
        self.assertEqual(clock.now, 30.0)
        self.assertEqual(clock.wall, datetime(2026, 12, 15, 23, 15, 30))

    def test_live_clock_uses_injected_time_and_start(self):
        ticks = iter([100.0, 100.0, 107.5])
        clock = LiveClock(datetime(2026, 12, 15, 22, 0, 0), perf=lambda: next(ticks))
        clock.update()
        clock.update()
        self.assertEqual(clock.now, 7.5)
        self.assertEqual(clock.wall, datetime(2026, 12, 15, 22, 0, 7, 500000))

    def test_clock_argument(self):
        self.assertEqual(parse_clock_arg("23:15").time().isoformat(), "23:15:00")
        self.assertEqual(parse_clock_arg("07:05:09").time().isoformat(), "07:05:09")
        for bad in ("25:00", "noon", "23-15", ""):
            with self.assertRaises(ValueError):
                parse_clock_arg(bad)


class VideoTimeTests(unittest.TestCase):
    def test_loitering_alert_uses_video_time(self):
        """30 s of video gives one alert at 30 s, however long processing takes."""
        clock, tracker = VideoClock(25.0), LoiterTracker(30.0, 3.0)
        states = {1: ZoneState(inside=False, near=True)}
        found = []
        for frame in range(0, 25 * 40):
            clock.update(frame)
            found += tracker.update([SimpleNamespace(track_id=1)], states, clock.now, clock.wall)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].kind, LOITERING)
        self.assertAlmostEqual(found[0].duration, 30.0, places=2)

    def test_events_carry_the_given_timestamp(self):
        stamp = datetime(2026, 12, 15, 23, 15, 4)
        monitor = ZoneMonitor(10, 3, 5)
        person = lambda x: SimpleNamespace(track_id=1, box=(x - 50, 100, x + 50, 500))
        for _ in range(4):
            monitor.update([person(200)], [RESTRICTED], [NEAR], 720, {1}, stamp)
        events = []
        for _ in range(4):
            events += monitor.update([person(700)], [RESTRICTED], [NEAR], 720, {1}, stamp)
        self.assertEqual([(e.kind, e.time) for e in events], [(ENTERED, stamp)])
        blocked = blocked_hours_events(events, BlockedHours("22:00", "06:00"))
        self.assertEqual(blocked[0].time, stamp)  # a controlled clock decides blocked hours


if __name__ == "__main__":
    unittest.main()
