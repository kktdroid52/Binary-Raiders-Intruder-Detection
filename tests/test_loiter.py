import unittest
from types import SimpleNamespace

from src.loiter import LoiterTracker
from src.monitor import LOITERING, ZoneState


def det(i):
    return SimpleNamespace(track_id=i)


NEAR = ZoneState(inside=False, near=True)
AWAY = ZoneState(inside=False, near=False)


class LoiterTests(unittest.TestCase):
    def setUp(self):
        self.tracker = LoiterTracker(30.0, 3.0)

    def run_for(self, people, start, end, step=0.5):
        """people: {id: state}. Returns [(time, event)]."""
        found, t = [], start
        while t <= end:
            visible = [det(i) for i in people]
            for event in self.tracker.update(visible, people, t):
                found.append((t, event))
            t += step
        return found

    def test_threshold(self):
        self.assertEqual(self.run_for({1: NEAR}, 0, 29.5), [])
        found = self.run_for({1: NEAR}, 30, 30)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][1].kind, LOITERING)
        self.assertAlmostEqual(found[0][1].duration, 30.0)

    def test_only_one_alert_per_stay(self):
        self.assertEqual(len(self.run_for({1: NEAR}, 0, 120)), 1)

    def test_reset_after_leaving(self):
        self.assertEqual(len(self.run_for({1: NEAR}, 0, 35)), 1)
        self.run_for({1: AWAY}, 35.5, 45)               # gone longer than the grace
        self.assertEqual(self.run_for({1: NEAR}, 45.5, 70), [])   # new timer, 24.5 s
        self.assertEqual(len(self.run_for({1: NEAR}, 70.5, 76)), 1)  # second episode

    def test_two_ids_have_independent_timers(self):
        self.run_for({1: NEAR}, 0, 14.5)
        found = self.run_for({1: NEAR, 2: NEAR}, 15, 45)
        self.assertEqual([(round(t), e.track_id) for t, e in found], [(30, 1), (45, 2)])

    def test_short_loss_keeps_timer_long_loss_resets(self):
        self.run_for({1: NEAR}, 0, 10)
        self.assertEqual(self.tracker.update([], {}, 12.0), [])    # gone 2 s
        found = self.run_for({1: NEAR}, 12.5, 30)
        self.assertEqual(len(found), 1)                         # counted from time 0
        self.tracker.update([], {}, 40.0)                          # gone more than 3 s
        self.assertEqual(self.tracker.timers, {})

    def test_hidden_feet_and_restricted_zone_do_not_count(self):
        hidden = ZoneState(inside=False, near=True, feet_hidden=True)
        inside = ZoneState(inside=True, near=True)
        self.assertEqual(self.run_for({1: hidden}, 0, 60), [])
        self.assertEqual(self.run_for({2: inside}, 0, 60), [])


if __name__ == "__main__":
    unittest.main()
