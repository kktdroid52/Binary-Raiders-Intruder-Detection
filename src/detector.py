from dataclasses import dataclass

import torch
from ultralytics import YOLO


@dataclass
class Detection:
    box: tuple  # (x1, y1, x2, y2) in pixels
    confidence: float
    track_id: int = -1


def pick_device(requested: str) -> str:
    """Return 'cuda:0' or 'cpu' for 'auto', 'gpu' or 'cpu'."""
    if requested == "cpu":
        return "cpu"
    if torch.cuda.is_available():
        return "cuda:0"
    if requested == "gpu":
        raise RuntimeError("GPU requested but PyTorch cannot use CUDA.")
    return "cpu"


class PersonDetector:
    def __init__(self, model_path, device, confidence, image_size, person_class):
        self.model = YOLO(str(model_path))
        self.device = device
        self.confidence = confidence
        self.image_size = image_size
        self.person_class = person_class

    def detect(self, frame) -> list:
        result = self.model.predict(
            frame,
            classes=[self.person_class],
            conf=self.confidence,
            imgsz=self.image_size,
            device=self.device,
            verbose=False,
        )[0]
        return [
            Detection(tuple(int(v) for v in box), float(score))
            for box, score in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist())
        ]

    def track(self, frame, tracker_config, low_conf) -> list:
        """Detect people and attach ByteTrack IDs."""
        result = self.model.track(
            frame,
            persist=True,  # keep tracker memory between frames
            tracker=str(tracker_config),
            classes=[self.person_class],
            conf=low_conf,
            imgsz=self.image_size,
            device=self.device,
            verbose=False,
        )[0]
        boxes = result.boxes
        if boxes.id is None:  # nothing confirmed yet
            return []
        unique = {}
        for box, score, tid in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.id.tolist()):
            unique[int(tid)] = Detection(tuple(int(v) for v in box), float(score), int(tid))
        return list(unique.values())
