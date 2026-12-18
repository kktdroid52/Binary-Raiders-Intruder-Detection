import csv
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
from openpyxl import load_workbook

from src import engine
from src.alert_log import FIELDS
from src.report import NoEventsError
from src.zones import load_zone_names, load_zones, save_zones


VALID_ZONES = {
    "restricted": [[(0.1, 0.1), (0.8, 0.1), (0.8, 0.8), (0.1, 0.8)]],
    "monitoring": [],
}


class FakeDetector:
    def __init__(self):
        self.frames = 0

    def track(self, frame, tracker_config, low_conf):
        self.frames += 1
        return []


class SlowFakeDetector(FakeDetector):
    def track(self, frame, tracker_config, low_conf):
        time.sleep(0.32)
        return super().track(frame, tracker_config, low_conf)


class FakeCamera:
    def __init__(self):
        self.released = False

    def read(self):
        time.sleep(0.005)
        return np.zeros((48, 64, 3), dtype=np.uint8)

    def release(self):
        self.released = True


class BrokenCamera(FakeCamera):
    def read(self):
        raise RuntimeError("camera unavailable")


class FakeFiniteVideo(FakeCamera):
    def __init__(self):
        super().__init__()
        self.fps = 10.0
        self.frame_index = -1

    def read(self):
        if self.frame_index >= 2:
            raise engine.StreamEnded()
        self.frame_index += 1
        return np.zeros((48, 64, 3), dtype=np.uint8)


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.zones_path = root / "zones.json"
        self.log_path = root / "alerts.csv"
        save_zones(self.zones_path, VALID_ZONES)
        self.config_patches = [
            mock.patch.object(engine.config, "ZONES_PATH", self.zones_path),
            mock.patch.object(engine.config, "LOG_PATH", self.log_path),
            mock.patch.object(engine.config, "TRACKER_PATH", root / "tracker.yaml"),
            mock.patch.object(engine.config, "MODEL_PATH", root / "model.pt"),
            mock.patch.object(engine.config, "FRAME_WIDTH", 64),
            mock.patch.object(engine.config, "FRAME_HEIGHT", 48),
            mock.patch.object(engine.config, "BLOCKED_HOURS_PATH", root / "blocked_hours.json"),
        ]
        for patcher in self.config_patches:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self.config_patches):
            patcher.stop()
        self.temp.cleanup()

    def test_worker_publishes_jpeg_and_stops_cleanly(self):
        camera = FakeCamera()
        monitor = engine.MonitorEngine()
        with mock.patch.object(engine, "pick_device", return_value="cpu"), \
                mock.patch.object(engine, "PersonDetector", return_value=FakeDetector()), \
            mock.patch.object(engine, "Camera", return_value=camera) as camera_factory, \
                mock.patch.object(engine, "write_tracker_config"):
            monitor.start()
            frame_id, jpeg = monitor.wait_for_frame(timeout=3)
            self.assertGreater(frame_id, 0)
            self.assertTrue(jpeg.startswith(b"\xff\xd8"))
            self.assertEqual(monitor.get_status()["state"], "running")
            self.assertEqual(monitor.calibration_frame(), jpeg)
            self.assertEqual(camera_factory.call_count, 1)
            self.assertTrue(monitor.stop(timeout=3))
        self.assertTrue(camera.released)
        status = monitor.get_status()
        self.assertEqual(status["state"], "stopped")
        self.assertIsNone(status["fps"])
        self.assertEqual(status["people_visible"], 0)
        self.assertFalse(status["model_loaded"])

    def test_preview_fps_remains_above_slow_inference_fps(self):
        camera = FakeCamera()
        monitor = engine.MonitorEngine()
        with mock.patch.object(engine, "pick_device", return_value="cpu"), \
                mock.patch.object(engine, "PersonDetector", return_value=SlowFakeDetector()), \
                mock.patch.object(engine, "Camera", return_value=camera), \
                mock.patch.object(engine, "write_tracker_config"):
            monitor.start()
            deadline = time.perf_counter() + 3
            status = monitor.get_status()
            while time.perf_counter() < deadline:
                status = monitor.get_status()
                if status["display_fps"] and status["inference_fps"]:
                    break
                time.sleep(0.05)
            self.assertIsNotNone(status["display_fps"])
            self.assertLessEqual(status["inference_fps"], 5.0)
            self.assertGreater(status["display_fps"], status["inference_fps"])
            monitor.stop(timeout=3)

    def test_camera_failure_is_reported_and_thread_exits(self):
        camera = BrokenCamera()
        monitor = engine.MonitorEngine()
        with mock.patch.object(engine, "pick_device", return_value="cpu"), \
                mock.patch.object(engine, "PersonDetector", return_value=FakeDetector()), \
                mock.patch.object(engine, "Camera", return_value=camera), \
                mock.patch.object(engine, "write_tracker_config"):
            monitor.start()
            monitor.wait_for_frame(timeout=3)
            self.assertEqual(monitor.get_status()["state"], "error")
            self.assertIn("camera unavailable", monitor.get_status()["last_error"])
        self.assertTrue(camera.released)

    def test_browser_frames_use_one_detector_and_isolate_sequential_sessions(self):
        monitor = engine.MonitorEngine()
        detectors = []

        def detector_factory(*args):
            detector = FakeDetector()
            detectors.append(detector)
            return detector

        def wait_until_running():
            for _ in range(300):
                if monitor.get_status()["state"] in ("running", "error"):
                    return monitor.get_status()
                time.sleep(0.01)
            self.fail("Browser inference engine did not finish starting.")

        with mock.patch.object(engine, "pick_device", return_value="cpu"), \
                mock.patch.object(engine, "PersonDetector", side_effect=detector_factory), \
                mock.patch.object(engine, "Camera", side_effect=AssertionError("server camera opened")), \
                mock.patch.object(engine, "write_tracker_config"):
            first = monitor.start_browser()
            self.assertEqual(wait_until_running()["state"], "running")
            overlay = monitor.process_browser_frame(
                first["session_id"], np.zeros((48, 64, 3), dtype=np.uint8))
            self.assertEqual((overlay["frame_width"], overlay["frame_height"]), (64, 48))
            self.assertTrue(overlay["inference_fps"] is None or overlay["inference_fps"] <= 5.0)
            self.assertEqual(detectors[0].frames, 1)
            with self.assertRaisesRegex(RuntimeError, "limited to 5 FPS"):
                monitor.process_browser_frame(
                    first["session_id"], np.zeros((48, 64, 3), dtype=np.uint8))
            monitor.update_browser_display_fps(first["session_id"], 29.5)
            self.assertEqual(monitor.get_status()["display_fps"], 29.5)
            with self.assertRaisesRegex(RuntimeError, "not active"):
                monitor.process_browser_frame("not-the-owner", np.zeros((48, 64, 3), dtype=np.uint8))
            self.assertTrue(monitor.stop_browser(first["session_id"]))

            second = monitor.start_browser()
            self.assertNotEqual(first["session_id"], second["session_id"])
            self.assertEqual(wait_until_running()["state"], "running")
            monitor.process_browser_frame(second["session_id"], np.zeros((48, 64, 3), dtype=np.uint8))
            self.assertEqual(detectors[1].frames, 1)
            self.assertTrue(monitor.stop_browser(second["session_id"]))

    def test_video_fallback_uses_shared_pipeline_and_removes_temporary_file(self):
        video_path = Path(self.temp.name) / "upload.mp4"
        video_path.write_bytes(b"temporary upload")
        video = FakeFiniteVideo()
        detectors = []

        def detector_factory(*args):
            detector = FakeDetector()
            detectors.append(detector)
            return detector

        monitor = engine.MonitorEngine()
        with mock.patch.object(engine, "pick_device", return_value="cpu"), \
                mock.patch.object(engine, "PersonDetector", side_effect=detector_factory), \
                mock.patch.object(engine, "VideoFile", return_value=video), \
                mock.patch.object(engine, "write_tracker_config"):
            monitor.start_video(video_path)
            monitor._thread.join(timeout=3)
        self.assertEqual(monitor.get_status()["state"], "stopped")
        self.assertGreater(monitor._frame_id, 0)
        self.assertEqual(len(detectors), 1)
        self.assertGreater(detectors[0].frames, 0)
        self.assertLessEqual(detectors[0].frames, 3)
        self.assertTrue(video.released)
        self.assertFalse(video_path.exists())

    def test_stopped_engine_captures_and_releases_calibration_camera(self):
        camera = FakeCamera()
        monitor = engine.MonitorEngine()
        with mock.patch.object(engine, "Camera", return_value=camera) as camera_factory:
            jpeg = monitor.calibration_frame()
        self.assertTrue(jpeg.startswith(b"\xff\xd8"))
        self.assertTrue(camera.released)
        self.assertEqual(camera_factory.call_count, 1)

    def test_zone_changes_are_validated_and_persisted(self):
        monitor = engine.MonitorEngine()
        saved = monitor.set_zones(VALID_ZONES)
        self.assertEqual(saved, load_zones(self.zones_path))
        empty = {"restricted": [], "monitoring": [],
                 "names": {"restricted": [], "monitoring": []}}
        self.assertEqual(monitor.set_zones(empty), {"restricted": [], "monitoring": []})
        self.assertEqual(load_zones(self.zones_path), {"restricted": [], "monitoring": []})
        with self.assertRaisesRegex(ValueError, "between 0 and 1"):
            monitor.set_zones({"restricted": [[(-0.1, 0), (1, 0), (1, 1)]], "monitoring": []})
        with self.assertRaisesRegex(ValueError, "non-zero area"):
            monitor.set_zones({"restricted": [[(0, 0), (0.5, 0.5), (1, 1)]], "monitoring": []})

    def test_empty_persistent_data_directory_is_seeded_with_default_zones(self):
        persistent_zones = Path(self.temp.name) / "volume" / "zones.json"
        with mock.patch.object(engine.config, "ZONES_PATH", persistent_zones):
            monitor = engine.MonitorEngine()
            loaded = monitor.reload_zones()
        self.assertTrue(persistent_zones.is_file())
        self.assertEqual(loaded["restricted"], load_zones(engine.config.BASE_DIR / "zones.json")["restricted"])

    def test_custom_zone_names_persist_and_validate(self):
        monitor = engine.MonitorEngine()
        names = {"restricted": ["Loading Bay"], "monitoring": []}
        monitor.set_zones({**VALID_ZONES, "names": names})
        self.assertEqual(monitor.get_zone_config()["names"], names)
        self.assertEqual(load_zone_names(self.zones_path, VALID_ZONES), names)
        with self.assertRaisesRegex(ValueError, "unique"):
            engine.validate_zone_names({"restricted": ["Same", "same"], "monitoring": []},
                                       {"restricted": [[], []], "monitoring": []})

    def test_blocked_hours_settings_persist_across_engine_instances(self):
        monitor = engine.MonitorEngine()
        settings = {"enabled": True, "start": "22:00", "end": "06:00"}
        self.assertEqual(monitor.update_blocked_hours_settings(settings), settings)
        restarted = engine.MonitorEngine()
        self.assertEqual(restarted.get_blocked_hours_settings(), settings)
        self.assertTrue(restarted._blocked_hours.is_blocked(datetime(2026, 12, 15, 23, 0)))
        with self.assertRaises(ValueError):
            monitor.update_blocked_hours_settings({"enabled": True, "start": "08:00", "end": "08:00"})

    def test_event_delete_and_clear_update_csv_and_excel_source(self):
        rows = [
            ["2026-12-15T10:00:00", "ENTERED_RESTRICTED_ZONE", "7", "Restricted Zone 1", "INFO", "Entered", ""],
            ["2026-12-15T10:05:00", "LOITERING_REVIEW", "8", "Monitoring Zone 1", "REVIEW", "Stayed", "30.0"],
        ]
        with open(self.log_path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(FIELDS)
            writer.writerows(rows)
        monitor = engine.MonitorEngine()
        monitor.delete_event(0)
        events, skipped = monitor.get_events()
        self.assertEqual((len(events), skipped, events[0].track_id), (1, 0, 8))
        with tempfile.TemporaryDirectory() as output:
            report_path = monitor.export_report(output)
            self.assertEqual(load_workbook(report_path)["Events"].max_row, 2)
        with open(self.log_path, newline="", encoding="utf-8") as file:
            saved_rows = list(csv.reader(file))
        self.assertEqual(saved_rows, [FIELDS, rows[1]])
        self.assertEqual(monitor.clear_events(), 1)
        with open(self.log_path, newline="", encoding="utf-8") as file:
            self.assertEqual(list(csv.reader(file)), [FIELDS])
        with self.assertRaises(NoEventsError):
            monitor.export_report(self.temp.name)

    def test_event_delete_does_not_trim_unselected_csv_rows(self):
        rows = [
            [f"2026-12-15T10:0{index}:00", "ENTERED_RESTRICTED_ZONE", str(index),
             "Restricted Zone 1", "INFO", "Entered", ""]
            for index in range(3)
        ]
        with open(self.log_path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(FIELDS)
            writer.writerows(rows)
        monitor = engine.MonitorEngine()
        with mock.patch.object(engine.config, "MAX_LOG_ROWS", 1):
            monitor.delete_event(0)
        events, skipped = monitor.get_events()
        self.assertEqual((len(events), skipped), (2, 0))


if __name__ == "__main__":
    unittest.main()