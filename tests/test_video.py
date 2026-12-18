import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

from src.camera import StillSource, StreamEnded, VideoFile


def make_video(path, frames=20, fps=10.0):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (64, 48))
    for i in range(frames):
        writer.write(np.full((48, 64, 3), i * 10, np.uint8))
    writer.release()


class VideoFileTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "clip.avi"

    def tearDown(self):
        self.dir.cleanup()

    def test_reads_every_frame_then_signals_the_end(self):
        make_video(self.path)
        video = VideoFile(self.path)
        try:
            self.assertAlmostEqual(video.fps, 10.0)
            for _ in range(20):
                video.read()
            self.assertEqual(video.frame_index, 19)
            with self.assertRaises(StreamEnded):
                video.read()
        finally:
            video.release()

    def test_missing_and_unreadable_files_give_clear_errors(self):
        with self.assertRaisesRegex(RuntimeError, "not found"):
            VideoFile(Path(self.dir.name) / "nope.avi")
        self.path.write_text("this is not a video")
        with self.assertRaisesRegex(RuntimeError, "Could not open"):
            VideoFile(self.path)

    def test_unusable_frame_rate_falls_back_to_30(self):
        self.path.write_bytes(b"x")
        fake = mock.Mock()
        fake.isOpened.return_value = True
        fake.get.side_effect = lambda prop: 0.0
        with mock.patch("cv2.VideoCapture", return_value=fake):
            self.assertEqual(VideoFile(self.path).fps, 30.0)

    def test_still_source_returns_copies(self):
        frame = np.zeros((4, 4, 3), np.uint8)
        still = StillSource(frame)
        still.read()[0, 0] = 255
        self.assertEqual(frame[0, 0, 0], 0)


if __name__ == "__main__":
    unittest.main()
