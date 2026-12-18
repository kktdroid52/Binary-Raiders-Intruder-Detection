import sys
from pathlib import Path

import cv2


class Camera:
    """Webcam wrapper that fails with a clear message."""

    def __init__(self, index: int, width: int, height: int):
        # DirectShow usually opens faster and more reliably on Windows.
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(index, backend)
        if not self.cap.isOpened():
            self.cap.release()
            raise RuntimeError(f"Could not open camera {index}.")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def read(self):
        ok, frame = self.cap.read()
        if not ok or frame is None:
            raise RuntimeError("Camera opened but returned no frame.")
        return frame

    def release(self):
        self.cap.release()


class StreamEnded(Exception):
    """A video file has no more frames."""


class VideoFile:
    """Plays a video file with the same read()/release() as Camera."""

    def __init__(self, path):
        if not Path(path).is_file():
            raise RuntimeError(f"Video file not found: {path}")
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            self.cap.release()
            raise RuntimeError(f"Could not open video '{path}'. Try an .mp4 or .avi file.")
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        if not 1.0 <= fps <= 240.0:  # also catches NaN
            print(f"[WARN] Video reports an unusable frame rate ({fps}). Assuming 30 FPS.")
            fps = 30.0
        self.fps = fps
        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.frame_index = -1

    def read(self):
        ok, frame = self.cap.read()
        if not ok or frame is None:
            raise StreamEnded()
        self.frame_index += 1
        return frame

    def release(self):
        self.cap.release()


class StillSource:
    """Repeats one frame, so zones can be drawn on a video's first frame."""

    def __init__(self, frame):
        self.frame = frame

    def read(self):
        return self.frame.copy()

    def release(self):
        pass
