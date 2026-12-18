"""Draw both zones with the mouse: click points, Enter, R, Esc."""
import cv2
import numpy as np


def draw_zones(camera, window):
    """Return new zones, or None if cancelled."""
    zones, points = {}, []

    def on_mouse(event, x, y, *_):
        if event == cv2.EVENT_LBUTTONDOWN:
            points.append((x, y))

    cv2.namedWindow(window)
    cv2.setMouseCallback(window, on_mouse)
    for name in ("restricted", "monitoring"):
        points.clear()
        zones[name], done = [], []
        while True:
            frame = camera.read()
            height, width = frame.shape[:2]
            for polygon in done:
                cv2.polylines(frame, [polygon], True, (0, 200, 0), 2)
            if points:
                cv2.polylines(frame, [np.array(points, np.int32)], len(points) > 2,
                              (0, 255, 255), 2)
                for point in points:
                    cv2.circle(frame, point, 4, (0, 255, 255), -1)
            cv2.putText(frame, f"{name} zone {len(done) + 1} | Enter=add, Enter again=next",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            cv2.putText(frame, "R=clear points  Esc=cancel", (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            cv2.imshow(window, frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                return None
            if key == ord("r"):
                points.clear()
            if key == 13 and len(points) >= 3:
                done.append(np.array(points, np.int32))
                zones[name].append([(round(x / width, 4), round(y / height, 4)) for x, y in points])
                points.clear()
            elif key == 13 and not points and (done or name == "monitoring"):
                break
    return zones
