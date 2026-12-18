import cv2

GREEN = (0, 200, 0)
WHITE = (255, 255, 255)


def draw_detections(frame, detections):
    for det in detections:
        x1, y1, x2, y2 = det.box
        cv2.rectangle(frame, (x1, y1), (x2, y2), GREEN, 2)
        cv2.putText(frame, f"person {det.confidence:.2f}", (x1, max(20, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, GREEN, 2)


def draw_status(frame, text):
    cv2.rectangle(frame, (0, 0), (frame.shape[1], 36), (0, 0, 0), -1)
    cv2.putText(frame, text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.65, WHITE, 2)

COLORS = [(0, 200, 0), (255, 140, 0), (0, 165, 255), (255, 0, 255),
          (0, 255, 255), (80, 80, 255), (255, 255, 0), (180, 105, 255)]


def draw_tracks(frame, detections, records):
    for det in detections:
        x1, y1, x2, y2 = det.box
        record = records[det.track_id]
        color = COLORS[det.track_id % len(COLORS)]
        state = "NEW" if record.age < 1 else f"TRACKING {record.age:.0f}s"
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, f"ID {det.track_id} | {det.confidence:.2f} | {state}",
                    (x1, max(55, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)


BLUE, RED, ORANGE = (255, 120, 0), (0, 0, 255), (0, 140, 255)


def draw_zone_areas(frame, restricted, monitoring, zone_names=None):
    groups = ((monitoring, GREEN, "MONITORING"), (restricted, RED, "RESTRICTED"))
    overlay = frame.copy()
    for polygons, color, _ in groups:
        for polygon in polygons:
            cv2.fillPoly(overlay, [polygon], color)
    cv2.addWeighted(overlay, 0.18, frame, 0.82, 0, frame)
    for polygons, color, name in groups:
        for number, polygon in enumerate(polygons, 1):
            cv2.polylines(frame, [polygon], True, color, 2)
            x, y = polygon[0]
            label = zone_names.get("monitoring" if name == "MONITORING" else "restricted", []) \
                if zone_names else []
            title = label[number - 1] if len(label) >= number else f"{name.title()} Zone {number}"
            cv2.putText(frame, title, (int(x) + 5, int(y) + 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)


def draw_zone_tracks(frame, detections, states, extras=None):
    for det in detections:
        x1, y1, x2, y2 = det.box
        state = states[det.track_id]
        color = RED if state.inside else GREEN if state.near else (230, 230, 230)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        extra = f" | {extras[det.track_id]}" if extras and det.track_id in extras else ""
        cv2.putText(frame, f"ID {det.track_id} | {det.confidence:.2f} | {state.label}{extra}",
                    (x1, max(55, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        cv2.circle(frame, ((x1 + x2) // 2, min(y2, frame.shape[0] - 6)), 6, color, -1)


def draw_banner(frame, text):
    bottom = frame.shape[0]
    cv2.rectangle(frame, (0, bottom - 40), (frame.shape[1], bottom), ORANGE, -1)
    cv2.putText(frame, text, (10, bottom - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)


BANNER_COLORS = {
    "ENTERED_RESTRICTED_ZONE": ORANGE,
    "EXITED_RESTRICTED_ZONE": (120, 200, 120),
    "LOITERING_REVIEW": (0, 215, 255),
    "BLOCKED_HOURS_ENTRY": (60, 60, 255),
}


def draw_banners(frame, banners):
    """banners: list of (text, kind). The newest three are stacked from the bottom."""
    height, width = frame.shape[:2]
    for row, (text, kind) in enumerate(reversed(banners[-3:])):
        top = height - 40 * (row + 1)
        cv2.rectangle(frame, (0, top), (width, top + 40), BANNER_COLORS.get(kind, ORANGE), -1)
        cv2.putText(frame, text, (10, top + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
