import csv
import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from src.dashboard import create_app
from src.report import EventRow


class StubEngine:
    def __init__(self):
        self.state = "stopped"
        self.browser_session = None
        self.browser_frames = 0
        self.display_fps = None
        self.blocked_hours = {"enabled": True, "start": "22:00", "end": "06:00"}
        self.zones = {
            "restricted": [[[0.1, 0.1], [0.8, 0.1], [0.8, 0.8]]],
            "monitoring": [],
            "names": {"restricted": ["Restricted Zone 1"], "monitoring": []},
        }
        self.events = [
            EventRow(datetime(2026, 12, 15, 10, 0), "ENTERED_RESTRICTED_ZONE", 7,
                     "Restricted Zone 1", "INFO", "Entered zone", record_id=0),
            EventRow(datetime(2026, 12, 15, 10, 5), "LOITERING_REVIEW", 8,
                     "Monitoring Zone 1", "REVIEW", "Stayed in zone", 30.0, record_id=1),
        ]

    def get_status(self):
        return {
            "state": self.state,
            "camera_connected": self.state == "running",
            "model_loaded": self.state == "running",
            "fps": 12.5 if self.state == "running" else None,
            "inference_fps": 5.0 if self.state == "running" else None,
            "display_fps": self.display_fps,
            "people_visible": 1 if self.state == "running" else 0,
            "frame_width": 64 if self.state == "running" else None,
            "frame_height": 48 if self.state == "running" else None,
            "event_count": len(self.events),
            "event_counts": {"restricted_entries": 1, "loitering": 1, "blocked_hours": 0},
            "skipped_log_rows": 0,
            "last_error": None,
        }

    def start(self):
        self.state = "starting"
        return self.get_status()

    def start_browser(self):
        self.browser_session = "test-browser-session"
        self.state = "running"
        return {"session_id": self.browser_session, "status": self.get_status()}

    def process_browser_frame(self, session_id, frame):
        if session_id != self.browser_session:
            raise RuntimeError("This browser camera session is not active.")
        self.browser_frames += 1
        return {"frame_width": frame.shape[1], "frame_height": frame.shape[0],
                "inference_fps": 5.0, "boxes": [], "zones": {"restricted": [], "monitoring": []},
                "zone_names": {"restricted": [], "monitoring": []}, "banners": []}

    def stop_browser(self, session_id):
        if session_id != self.browser_session:
            return False
        self.browser_session = None
        self.state = "stopped"
        return True

    def update_browser_display_fps(self, session_id, fps):
        if session_id == self.browser_session:
            self.display_fps = fps

    def start_video(self, video_path):
        Path(video_path).unlink(missing_ok=True)
        self.state = "running"
        return self.get_status()

    def stop(self):
        self.state = "stopped"
        return True

    def get_blocked_hours_settings(self):
        return dict(self.blocked_hours)

    def update_blocked_hours_settings(self, settings):
        from src.schedule import BlockedHours
        BlockedHours(settings["start"], settings["end"], settings["enabled"])
        self.blocked_hours = settings
        return self.get_blocked_hours_settings()

    def get_events(self):
        return self.events, 0

    def delete_event(self, record_id):
        for index, event in enumerate(self.events):
            if event.record_id == record_id:
                del self.events[index]
                return
        raise IndexError("Event record no longer exists.")

    def clear_events(self):
        deleted = len(self.events)
        self.events.clear()
        return deleted

    def export_report(self, out_dir, start=None, end=None, event_types=None):
        from src.report import export_report
        return export_report(self._log_path, out_dir, start, end, event_types)

    def reload_zones(self):
        return self.zones

    def get_zone_config(self):
        return self.zones

    def set_zones(self, zones):
        self.zones = zones
        return self.zones

    def wait_for_frame(self, after_id=0, timeout=10.0):
        if after_id:
            self.state = "stopped"
            return 1, None
        return 1, b"\xff\xd8fake-jpeg\xff\xd9"

    def calibration_frame(self):
        return b"\xff\xd8fake-jpeg\xff\xd9"


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.engine = StubEngine()
        self.app = create_app(self.engine)
        self.app.testing = True
        self.client = self.app.test_client()

    def test_dashboard_and_status_routes(self):
        page = self.client.get("/")
        status = self.client.get("/api/status")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Monitoring overview", page.data)
        self.assertEqual(status.json["state"], "stopped")
        self.assertEqual(status.json["event_count"], 2)

    def test_blocked_hours_settings_route_supports_overnight_and_validation(self):
        self.assertEqual(self.client.get("/api/settings/blocked-hours").json,
                         {"enabled": True, "start": "22:00", "end": "06:00"})
        saved = self.client.put("/api/settings/blocked-hours", json={
            "enabled": False, "start": "23:15", "end": "05:45",
        })
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json, {"enabled": False, "start": "23:15", "end": "05:45"})
        invalid = self.client.put("/api/settings/blocked-hours", json={
            "enabled": True, "start": "10:00", "end": "10:00",
        })
        self.assertEqual(invalid.status_code, 400)

    def test_event_delete_and_clear_routes(self):
        deleted = self.client.delete("/api/events/1")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get("/api/events").json["total"], 1)
        self.assertEqual(self.client.delete("/api/events/1").status_code, 404)
        cleared = self.client.delete("/api/events")
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(cleared.json["deleted"], 1)
        self.assertEqual(self.client.get("/api/events").json["total"], 0)

    def test_monitoring_controls_and_frame_routes(self):
        self.assertEqual(self.client.post("/api/monitoring/start").status_code, 202)
        frame = self.client.get("/api/frame")
        self.assertEqual(frame.mimetype, "image/jpeg")
        stream = self.client.get("/video_feed", buffered=False)
        self.assertIn(b"--frame", next(iter(stream.response)))
        self.assertTrue(self.client.post("/api/monitoring/stop").json["stopped"])

    def test_browser_camera_frame_session_and_stop_routes(self):
        started = self.client.post("/api/browser/start")
        self.assertEqual(started.status_code, 202)
        session_id = started.json["session_id"]
        image = np.zeros((48, 64, 3), dtype=np.uint8)
        encoded, jpeg = cv2.imencode(".jpg", image)
        self.assertTrue(encoded)
        response = self.client.post("/api/browser/frame", data=jpeg.tobytes(),
                                    headers={"Content-Type": "image/jpeg",
                                             "X-Session-ID": session_id})
        self.assertEqual(response.mimetype, "application/json")
        self.assertEqual(response.json["frame_width"], 64)
        denied = self.client.post("/api/browser/frame", data=jpeg.tobytes(),
                                  headers={"Content-Type": "image/jpeg",
                                           "X-Session-ID": "other-session"})
        self.assertEqual(denied.status_code, 409)
        self.assertTrue(self.client.post("/api/browser/stop",
                                         headers={"X-Session-ID": session_id}).json["stopped"])

    def test_browser_display_metrics_route(self):
        session_id = self.client.post("/api/browser/start").json["session_id"]
        response = self.client.post("/api/browser/metrics", json={"display_fps": 29.5},
                                    headers={"X-Session-ID": session_id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.engine.display_fps, 29.5)

    def test_video_upload_fallback_route(self):
        response = self.client.post("/api/monitoring/upload", data={
            "video": (io.BytesIO(b"test video bytes"), "sample.mp4"),
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 202)
        invalid = self.client.post("/api/monitoring/upload", data={
            "video": (io.BytesIO(b"not a supported format"), "sample.txt"),
        }, content_type="multipart/form-data")
        self.assertEqual(invalid.status_code, 400)

    def test_browser_frame_rejects_bad_jpeg_and_oversized_payload(self):
        session_id = self.client.post("/api/browser/start").json["session_id"]
        bad = self.client.post("/api/browser/frame", data=b"not-jpeg",
                               headers={"Content-Type": "image/jpeg", "X-Session-ID": session_id})
        self.assertEqual(bad.status_code, 400)
        large = self.client.post("/api/browser/frame", data=b"x" * (2 * 1024 * 1024 + 1),
                                 headers={"Content-Type": "image/jpeg", "X-Session-ID": session_id})
        self.assertEqual(large.status_code, 413)

    def test_zone_calibration_frame_route(self):
        response = self.client.get("/api/zones/frame")
        self.assertEqual(response.mimetype, "image/jpeg")
        self.assertTrue(response.data.startswith(b"\xff\xd8"))

    def test_event_filter_search_and_pagination_use_real_rows(self):
        newest = self.client.get("/api/events?page=1&per_page=1")
        self.assertEqual(newest.json["events"][0]["event_type"], "LOITERING_REVIEW")
        response = self.client.get("/api/events?type=LOITERING_REVIEW&search=stayed&page=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["total"], 1)
        self.assertEqual(response.json["events"][0]["tracking_id"], 8)
        self.assertEqual(self.client.get("/api/events?start=bad").status_code, 400)

    def test_zone_reload_and_save(self):
        self.assertEqual(self.client.get("/api/zones").json, self.engine.zones)
        changed = {
            "restricted": [[[0.2, 0.2], [0.9, 0.2], [0.9, 0.9]]],
            "monitoring": [],
            "names": {"restricted": ["Loading Bay"], "monitoring": []},
        }
        saved = self.client.put("/api/zones", json=changed)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json, changed)

    def test_excel_download_contains_a_valid_workbook(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "alerts.csv"
            with open(log_path, "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["timestamp", "event_type", "track_id", "zone", "status",
                                 "description", "duration_s"])
                writer.writerow(["2026-12-15T10:00:00", "ENTERED_RESTRICTED_ZONE", "7",
                                 "Restricted Zone 1", "INFO", "Entered", ""])
            self.engine._log_path = log_path
            response = self.client.get("/api/reports/export")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype,
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertTrue(response.data.startswith(b"PK"))


if __name__ == "__main__":
    unittest.main()