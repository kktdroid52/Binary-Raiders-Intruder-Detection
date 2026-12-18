import unittest
from types import SimpleNamespace

import numpy as np

from src.monitor import ENTERED, EXITED, ZoneMonitor

RESTRICTED = np.array([(500, 200), (900, 200), (900, 700), (500, 700)], np.int32)
NEAR = np.array([(300, 200), (500, 200), (500, 700), (300, 700)], np.int32)


def person(x, track_id=1, bottom=500):
    return SimpleNamespace(track_id=track_id, box=(x - 50, 100, x + 50, bottom))


class ZoneTests(unittest.TestCase):
    def setUp(self):
        self.monitor = ZoneMonitor(10, 3, 5)

    def run_frames(self, *people, frames=5):
        events = []
        for _ in range(frames):
            events += self.monitor.update(people, [RESTRICTED], [NEAR], 720, {1, 2})
        return [(e.track_id, e.kind) for e in events]

    def test_enter_and_exit_once_each(self):
        self.assertEqual(self.run_frames(person(200)), [])
        self.assertEqual(self.run_frames(person(700), frames=30), [(1, ENTERED)])
        self.assertEqual(self.run_frames(person(200)), [(1, EXITED)])

    def test_first_seen_inside_is_not_entry(self):
        self.assertEqual(self.run_frames(person(700)), [])
        self.assertTrue(self.monitor.states[1].inside)

    def test_edge_jitter_and_single_frame_ignored(self):
        self.run_frames(person(200))
        for x in (495, 505, 498, 503):
            self.assertEqual(self.run_frames(person(x)), [])
        self.assertEqual(self.run_frames(person(700), frames=1), [])

    def test_two_people_are_independent(self):
        self.run_frames(person(200), person(200, 2))
        self.assertEqual(self.run_frames(person(700), person(200, 2)), [(1, ENTERED)])
        self.assertEqual(self.run_frames(person(700), person(700, 2)), [(2, ENTERED)])

    def test_temporary_loss_and_hidden_feet(self):
        self.run_frames(person(700))
        self.assertEqual(self.run_frames(), [])
        self.assertEqual(self.run_frames(person(200, bottom=719)), [])
        self.assertEqual(self.run_frames(person(700)), [])

    def test_no_restricted_zones_is_a_valid_inactive_state(self):
        person_in_monitoring = person(400)
        events = self.monitor.update([person_in_monitoring], [], [NEAR], 720, {1})
        self.assertEqual(events, [])
        self.assertFalse(self.monitor.states[1].inside)


if __name__ == "__main__":
    unittest.main()
