import unittest
from datetime import datetime, time

from src.monitor import BLOCKED, ENTERED, EXITED, Event
from src.schedule import BlockedHours, blocked_hours_events, build_blocked_hours


def at(hour, minute=0):
    return datetime(2026, 12, 15, hour, minute)


class ScheduleTests(unittest.TestCase):
    def test_same_day_window(self):
        window = BlockedHours("09:00", "17:00")
        self.assertTrue(window.is_blocked(at(9)))
        self.assertTrue(window.is_blocked(at(16, 59)))
        self.assertFalse(window.is_blocked(at(17)))
        self.assertFalse(window.is_blocked(at(8, 59)))

    def test_overnight_window(self):
        window = BlockedHours("22:00", "06:00")
        for moment in (at(22), at(23, 59), at(0), at(5, 59)):
            self.assertTrue(window.is_blocked(moment), moment)
        for moment in (at(6), at(12), at(21, 59)):
            self.assertFalse(window.is_blocked(moment), moment)

    def test_disabled_and_bad_input(self):
        self.assertFalse(BlockedHours("22:00", "06:00", enabled=False).is_blocked(at(23)))
        with self.assertRaises(ValueError):
            BlockedHours("25:00", "06:00")
        with self.assertRaises(ValueError):
            BlockedHours("10:00", "10:00")
        with self.assertRaises(ValueError):
            build_blocked_hours(True, "22:00", "06:00", override="22:00")

    def test_override_and_time_objects(self):
        window = build_blocked_hours(False, "22:00", "06:00", override="00:00-23:59")
        self.assertTrue(window.enabled)
        self.assertTrue(window.is_blocked(time(12, 0)))

    def test_one_blocked_event_per_entry_only(self):
        window = BlockedHours("22:00", "06:00")
        entry = Event(at(22, 15), 4, ENTERED)
        exit_ = Event(at(22, 16), 4, EXITED)
        day_entry = Event(at(12), 5, ENTERED)
        found = blocked_hours_events([entry, exit_, day_entry], window)
        self.assertEqual([(e.kind, e.track_id) for e in found], [(BLOCKED, 4)])
        self.assertIn("22:15:00", str(found[0]))


if __name__ == "__main__":
    unittest.main()
