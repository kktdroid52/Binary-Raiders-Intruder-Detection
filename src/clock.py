"""Time sources. `now` (seconds) drives timers; `wall` (a datetime) stamps events.

Live webcam: both come from this computer's clock, as before.
Video file: both come from the frame number, so results do not depend on how fast
the computer processes the video.
"""
import time
from datetime import datetime, timedelta


def parse_clock_arg(text):
    """Turn 'HH:MM' or 'HH:MM:SS' into today's date at that time."""
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            moment = datetime.strptime(text.strip(), fmt).time()
            return datetime.combine(datetime.now().date(), moment)
        except ValueError:
            continue
    raise ValueError(f"Bad --clock value '{text}'. Use HH:MM or HH:MM:SS, e.g. 23:15.")


class LiveClock:
    def __init__(self, start_wall=None, perf=time.perf_counter, wall=datetime.now):
        self._perf = perf
        self._t0 = perf()
        self._wall0 = start_wall or wall()
        self.now = 0.0
        self.wall = self._wall0

    def update(self, frame_index=None):
        self.now = self._perf() - self._t0
        self.wall = self._wall0 + timedelta(seconds=self.now)


class VideoClock:
    def __init__(self, fps, start_wall=None):
        self.fps = fps
        self._wall0 = start_wall or datetime.now()
        self.now = 0.0
        self.wall = self._wall0

    def update(self, frame_index):
        self.now = frame_index / self.fps
        self.wall = self._wall0 + timedelta(seconds=self.now)
