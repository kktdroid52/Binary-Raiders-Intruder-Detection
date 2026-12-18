"""Thread-owned live monitoring pipeline for the local dashboard."""
import copy
import math
import secrets
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2

import config
from src.alert_log import AlertLogger
from src.camera import Camera, StreamEnded, VideoFile
from src.clock import LiveClock, VideoClock
from src.detector import PersonDetector, pick_device
from src.drawing import draw_banners, draw_status, draw_zone_areas, draw_zone_tracks
from src.loiter import LoiterTracker
from src.monitor import ZoneMonitor
from src.report import export_report as build_report, read_events
from src.schedule import (blocked_hours_events, build_blocked_hours,
                          load_blocked_hours_settings, save_blocked_hours_settings)
from src.tracking import TrackRegistry, write_tracker_config
from src.zones import load_zone_names, load_zones, save_zones, to_pixels, zone_name


class MonitorEngine:
    """Own one camera and one detector in a stoppable background thread."""

    def __init__(self, camera_index=None):
        self.camera_index = config.CAMERA_INDEX if camera_index is None else camera_index
        self._condition = threading.Condition(threading.RLock())
        self._log_lock = threading.Lock()
        self._logger = None
        self._capture_lock = threading.Lock()
        self._frame_lock = threading.Lock()
        self._overlay_lock = threading.Lock()
        self._blocked_settings = load_blocked_hours_settings(
            config.BLOCKED_HOURS_PATH, config.BLOCKED_HOURS_ENABLED,
            config.BLOCKED_START, config.BLOCKED_END)
        self._blocked_hours = build_blocked_hours(
            self._blocked_settings["enabled"], self._blocked_settings["start"],
            self._blocked_settings["end"])
        self._stop_event = threading.Event()
        self._thread = None
        self._source = None
        self._browser_session_id = None
        self._last_browser_frame = 0.0
        self._browser_frames_received = 0
        self._video_path = None
        self._pipeline = None
        self._overlay = None
        self._latest_raw_frame = None
        self._capture_seq = 0
        self._latest_frame_index = None
        self._capture_ended = False
        self._capture_error = None
        self._frame_id = 0
        self._jpeg = None
        self._zones = None
        self._zone_names = None
        self._status = {
            "state": "stopped",
            "camera_connected": False,
            "model_loaded": False,
            "fps": None,
            "people_visible": 0,
            "frame_width": None,
            "frame_height": None,
            "started_at": None,
            "last_error": None,
        }

    def start(self):
        return self._start("camera")

    def start_browser(self):
        session_id = secrets.token_urlsafe(24)
        status = self._start("browser", session_id=session_id)
        return {"session_id": session_id, "status": status}

    def start_video(self, video_path):
        return self._start("video", video_path=video_path)

    def _start(self, source, session_id=None, video_path=None):
        with self._condition:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("Monitoring is already starting, running, or stopping.")
            if not self._capture_lock.acquire(blocking=False):
                raise RuntimeError("The camera is currently being opened for a calibration frame.")
            self._stop_event.clear()
            self._jpeg = None
            self._latest_raw_frame = None
            self._capture_seq = 0
            self._latest_frame_index = None
            self._capture_ended = False
            self._capture_error = None
            self._overlay = None
            self._source = source
            self._browser_session_id = session_id
            self._last_browser_frame = 0.0
            self._browser_frames_received = 0
            self._video_path = video_path
            self._status.update({
                "state": "starting",
                "input_source": source,
                "camera_connected": False,
                "model_loaded": False,
                "fps": None,
                "inference_fps": None,
                "display_fps": None,
                "capture_fps": None,
                "people_visible": 0,
                "frame_width": None,
                "frame_height": None,
                "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "last_error": None,
            })
            self._thread = threading.Thread(target=self._run, name="binary-raiders-monitor", daemon=True)
            try:
                self._thread.start()
            except Exception:
                self._capture_lock.release()
                raise
            return self.get_status()

    def stop_browser(self, session_id):
        with self._condition:
            if self._source != "browser" or not session_id or session_id != self._browser_session_id:
                return False
        stopped = self.stop()
        if stopped:
            with self._condition:
                self._browser_session_id = None
        return stopped

    def process_browser_frame(self, session_id, frame):
        height, width = frame.shape[:2]
        if width > 1280 or height > 720:
            raise ValueError("Browser frames must be at most 1280×720 pixels.")
        with self._condition:
            if (self._source != "browser" or session_id != self._browser_session_id
                    or self._status["state"] != "running"):
                raise RuntimeError("This browser camera session is not active.")
            now = time.perf_counter()
            if self._browser_frames_received and now - self._last_browser_frame < 0.2:
                raise RuntimeError("Inference frame rate is limited to 5 FPS.")
            self._last_browser_frame = now
            self._browser_frames_received += 1
            self._latest_raw_frame = frame.copy()
            self._capture_seq += 1
            self._status["frame_width"] = width
            self._status["frame_height"] = height
        try:
            return self._process_frame(frame, browser_session_id=session_id)
        except Exception as error:
            # Browser inference runs on the request worker, so an exception
            # cannot naturally reach _run(). Mark it fatal and wake the owner
            # thread explicitly; otherwise the session could remain reported
            # as running after YOLO/tracking has failed.
            with self._condition:
                self._status.update({
                    "state": "error",
                    "camera_connected": False,
                    "last_error": f"{type(error).__name__}: {error}",
                })
                self._stop_event.set()
                self._condition.notify_all()
            raise

    def update_browser_display_fps(self, session_id, fps):
        try:
            fps = float(fps)
        except (TypeError, ValueError):
            return
        if not math.isfinite(fps) or not 0 <= fps <= 120:
            return
        with self._condition:
            if self._source == "browser" and session_id == self._browser_session_id:
                self._status["display_fps"] = round(fps, 1)

    def stop(self, timeout=10.0):
        with self._condition:
            thread = self._thread
            if thread is None or not thread.is_alive():
                if self._status["state"] != "error":
                    self._status["state"] = "stopped"
                return True
            self._stop_event.set()
            if self._status["state"] in ("starting", "running"):
                self._status["state"] = "stopping"
            self._condition.notify_all()
        thread.join(timeout)
        return not thread.is_alive()

    def get_status(self):
        with self._condition:
            result = dict(self._status)
        with self._log_lock:
            events, skipped = read_events(config.LOG_PATH)
        result["event_count"] = len(events)
        result["event_counts"] = {
            "restricted_entries": sum(e.event_type == "ENTERED_RESTRICTED_ZONE" for e in events),
            "loitering": sum(e.event_type == "LOITERING_REVIEW" for e in events),
            "blocked_hours": sum(e.event_type == "BLOCKED_HOURS_ENTRY" for e in events),
        }
        result["skipped_log_rows"] = skipped
        result["blocked_hours"] = self.get_blocked_hours_settings()
        return result

    def get_blocked_hours_settings(self):
        with self._condition:
            return dict(self._blocked_settings)

    def update_blocked_hours_settings(self, settings):
        normalized = save_blocked_hours_settings(config.BLOCKED_HOURS_PATH, settings)
        blocked = build_blocked_hours(normalized["enabled"], normalized["start"], normalized["end"])
        with self._condition:
            self._blocked_settings = normalized
            self._blocked_hours = blocked
            return dict(self._blocked_settings)

    def get_events(self):
        with self._log_lock:
            return read_events(config.LOG_PATH)

    def delete_event(self, record_id):
        with self._log_lock:
            if self._logger is None:
                self._logger = AlertLogger(config.LOG_PATH, config.MAX_LOG_ROWS,
                                           config.DUPLICATE_WINDOW, initialize=False)
            if not self._logger.delete_record(record_id):
                raise IndexError("Event record no longer exists.")

    def clear_events(self):
        with self._log_lock:
            if self._logger is None:
                self._logger = AlertLogger(config.LOG_PATH, config.MAX_LOG_ROWS,
                                           config.DUPLICATE_WINDOW, initialize=False)
            return self._logger.clear()

    def export_report(self, out_dir, start=None, end=None, event_types=None):
        with self._log_lock:
            return build_report(config.LOG_PATH, out_dir, start, end, event_types)

    def get_zones(self):
        with self._condition:
            needs_load = self._zones is None
        if needs_load:
            self.reload_zones()
        with self._condition:
            return copy.deepcopy(self._zones)

    def get_zone_config(self):
        self.get_zones()
        with self._condition:
            return {**copy.deepcopy(self._zones), "names": copy.deepcopy(self._zone_names)}

    def reload_zones(self):
        with self._condition:
            self._seed_zones_if_needed()
            zones = load_zones(config.ZONES_PATH)
            names = load_zone_names(config.ZONES_PATH, zones)
            self._zones = zones
            self._zone_names = names
            return {**copy.deepcopy(self._zones), "names": copy.deepcopy(self._zone_names)}

    @staticmethod
    def _seed_zones_if_needed():
        target = Path(config.ZONES_PATH)
        bundled = config.BASE_DIR / "zones.json"
        if target.exists() or target.resolve() == bundled.resolve() or not bundled.is_file():
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bundled, target)

    def set_zones(self, zones):
        normalized = validate_zones(zones)
        names = validate_zone_names(zones.get("names"), normalized)
        with self._condition:
            save_zones(config.ZONES_PATH, normalized, names)
            self._zones = normalized
            self._zone_names = names
            return copy.deepcopy(self._zones)

    def wait_for_frame(self, after_id=0, timeout=10.0):
        with self._condition:
            self._condition.wait_for(
                lambda: self._frame_id > after_id or self._status["state"] in ("stopped", "error"),
                timeout=max(0.0, timeout),
            )
            return self._frame_id, self._jpeg

    def calibration_frame(self):
        with self._condition:
            if self._thread is not None and self._thread.is_alive():
                if self._jpeg is not None:
                    return self._jpeg
                raise RuntimeError("Monitoring is starting; wait for its first camera frame.")
            if not self._capture_lock.acquire(blocking=False):
                raise RuntimeError("The camera is already in use.")
        camera = None
        try:
            camera = Camera(self.camera_index, config.FRAME_WIDTH, config.FRAME_HEIGHT)
            frame = camera.read()
            zone_config = self.get_zone_config()
            height, width = frame.shape[:2]
            restricted = [to_pixels(p, width, height) for p in zone_config["restricted"]]
            monitoring = [to_pixels(p, width, height) for p in zone_config["monitoring"]]
            draw_zone_areas(frame, restricted, monitoring, zone_config["names"])
            draw_status(frame, "ZONE CALIBRATION FRAME")
            encoded, buffer = cv2.imencode(".jpg", frame)
            if not encoded:
                raise RuntimeError("Could not encode the camera calibration frame.")
            return buffer.tobytes()
        finally:
            if camera is not None:
                camera.release()
            self._capture_lock.release()

    def _run(self):
        camera = None
        video_path = self._video_path
        try:
            device = pick_device("auto")
            detector = PersonDetector(config.MODEL_PATH, device, config.CONFIDENCE,
                                      config.IMAGE_SIZE, config.PERSON_CLASS_ID)
            with self._condition:
                self._status["model_loaded"] = True

            write_tracker_config(config.TRACKER_PATH, config.CONFIDENCE,
                                 config.TRACK_LOW_CONF, config.TRACK_BUFFER)
            zones = self.get_zones()
            monitor = ZoneMonitor(config.EDGE_MARGIN, config.CONFIRM_FRAMES,
                                  config.FEET_HIDDEN_PX)
            loiter = LoiterTracker(config.LOITER_SECONDS, config.LOITER_GRACE)
            with self._log_lock:
                logger = AlertLogger(config.LOG_PATH, config.MAX_LOG_ROWS,
                                     config.DUPLICATE_WINDOW)
                self._logger = logger
            registry = TrackRegistry(config.FORGET_AFTER)
            if self._source == "camera":
                camera = Camera(self.camera_index, config.FRAME_WIDTH, config.FRAME_HEIGHT)
                clock = LiveClock()
            elif self._source == "video":
                camera = VideoFile(video_path)
                clock = VideoClock(camera.fps)
            else:
                clock = LiveClock()
            pipeline = {
                "detector": detector,
                "device": device,
                "registry": registry,
                "monitor": monitor,
                "loiter": loiter,
                "logger": logger,
                "clock": clock,
                "previous_inference": None,
                "inference_fps": None,
                "banners": [],
            }
            with self._frame_lock:
                self._pipeline = pipeline
            with self._condition:
                self._status["camera_connected"] = True
                self._status["state"] = "running"
                if self._source == "browser":
                    self._last_browser_frame = time.perf_counter()
                self._condition.notify_all()

            if self._source == "browser":
                while not self._stop_event.wait(0.1):
                    # Browser frame delivery is independent from the monitoring
                    # session.  A tab refresh, a temporary fetch failure, or a
                    # camera-track reconnect must not release the session; the
                    # explicit Stop action owns its lifetime.
                    continue
            else:
                capture_thread = threading.Thread(
                    target=self._capture_loop,
                    args=(camera, camera.fps if self._source == "video" else None),
                    name="binary-raiders-capture", daemon=True)
                inference_thread = threading.Thread(
                    target=self._inference_loop, args=(self._source == "video",),
                    name="binary-raiders-inference", daemon=True)
                capture_thread.start()
                inference_thread.start()
                display_previous = None
                display_fps = 0.0
                preview_period = 1 / 30
                while not self._stop_event.is_set():
                    loop_started = time.perf_counter()
                    with self._condition:
                        frame = (None if self._latest_raw_frame is None
                                 else self._latest_raw_frame.copy())
                        capture_ended = self._capture_ended
                        capture_error = self._capture_error
                    if capture_error is not None:
                        raise RuntimeError(str(capture_error))
                    if frame is not None:
                        instant = 1 / max(loop_started - display_previous, 1e-6) \
                            if display_previous is not None else 0.0
                        display_fps = instant if display_fps == 0 else 0.85 * display_fps + 0.15 * instant
                        display_previous = loop_started
                        self._publish_preview(frame, display_fps, device)
                    if capture_ended and not inference_thread.is_alive():
                        break
                    self._stop_event.wait(max(0, preview_period - (time.perf_counter() - loop_started)))
                self._stop_event.set()
                if camera is not None:
                    camera.release()
                capture_thread.join(timeout=2)
                inference_thread.join(timeout=2)
        except Exception as error:
            with self._condition:
                self._status.update({
                    "state": "error",
                    "camera_connected": False,
                    "last_error": f"{type(error).__name__}: {error}",
                })
                self._condition.notify_all()
        finally:
            if camera is not None:
                try:
                    camera.release()
                except Exception:
                    pass
            if video_path is not None:
                try:
                    Path(video_path).unlink(missing_ok=True)
                except OSError:
                    pass
            with self._frame_lock:
                self._pipeline = None
            with self._condition:
                self._latest_raw_frame = None
                self._capture_ended = True
                self._condition.notify_all()
            with self._condition:
                self._status["camera_connected"] = False
                self._status["model_loaded"] = False
                self._status["fps"] = None
                self._status["inference_fps"] = None
                self._status["display_fps"] = None
                self._status["capture_fps"] = None
                self._status["people_visible"] = 0
                if self._status["state"] != "error":
                    self._status["state"] = "stopped"
                self._condition.notify_all()
            self._capture_lock.release()

    def _capture_loop(self, camera, pace_fps=None):
        next_capture = time.perf_counter()
        previous_capture = None
        capture_fps = 0.0
        try:
            while not self._stop_event.is_set():
                frame = camera.read()
                now = time.perf_counter()
                if previous_capture is not None:
                    instant = 1 / max(now - previous_capture, 1e-6)
                    capture_fps = instant if capture_fps == 0 else 0.85 * capture_fps + 0.15 * instant
                previous_capture = now
                with self._condition:
                    self._latest_raw_frame = frame
                    self._capture_seq += 1
                    self._latest_frame_index = getattr(camera, "frame_index", None)
                    self._status["capture_fps"] = round(capture_fps, 1) if capture_fps else None
                    self._condition.notify_all()
                if pace_fps:
                    next_capture += 1 / pace_fps
                    self._stop_event.wait(max(0, next_capture - time.perf_counter()))
        except StreamEnded:
            with self._condition:
                self._capture_ended = True
                self._condition.notify_all()
        except Exception as error:
            with self._condition:
                self._capture_error = error
                self._capture_ended = True
                self._condition.notify_all()

    def _inference_loop(self, video_mode=False):
        last_seq = 0
        next_inference = 0.0
        minimum_interval = 1 / 5
        while not self._stop_event.is_set():
            with self._condition:
                self._condition.wait_for(
                    lambda: self._stop_event.is_set() or self._capture_error is not None
                    or self._capture_seq > last_seq or self._capture_ended,
                    timeout=0.1)
                if self._stop_event.is_set() or self._capture_error is not None:
                    return
                if self._capture_ended and self._capture_seq <= last_seq:
                    return
                if self._capture_seq <= last_seq:
                    continue
                delay = next_inference - time.perf_counter()
                if delay > 0:
                    self._condition.wait(timeout=delay)
                    continue
                frame = self._latest_raw_frame.copy()
                frame_index = self._latest_frame_index if video_mode else None
                last_seq = self._capture_seq
            try:
                inference_started = time.perf_counter()
                self._process_frame(frame, frame_index=frame_index)
            except Exception as error:
                with self._condition:
                    self._capture_error = error
                    self._capture_ended = True
                    self._condition.notify_all()
                return
            next_inference = inference_started + minimum_interval

    def _publish_preview(self, frame, display_fps, device):
        with self._overlay_lock:
            overlay = copy.deepcopy(self._overlay)
        height, width = frame.shape[:2]
        if overlay is not None:
            restricted = [to_pixels(p, width, height) for p in overlay["zones"]["restricted"]]
            monitoring = [to_pixels(p, width, height) for p in overlay["zones"]["monitoring"]]
            draw_zone_areas(frame, restricted, monitoring, overlay["zone_names"])
            draw_zone_tracks(frame, overlay["detections"], overlay["states"])
            draw_banners(frame, overlay["banners"])
        with self._condition:
            inference_fps = self._status["inference_fps"]
        inference_text = "--" if inference_fps is None else f"{inference_fps:.1f}"
        draw_status(frame, f"Display: {display_fps:.1f} FPS | Inference: {inference_text} FPS | {device}")
        encoded, buffer = cv2.imencode(".jpg", frame)
        if not encoded:
            return
        with self._condition:
            self._frame_id += 1
            self._jpeg = buffer.tobytes()
            self._status.update({
                "state": "running",
                "camera_connected": True,
                "display_fps": round(display_fps, 1),
                "frame_width": width,
                "frame_height": height,
            })
            self._condition.notify_all()

    def _process_frame(self, frame, frame_index=None, browser_session_id=None):
        with self._frame_lock:
            if self._pipeline is None:
                raise RuntimeError("The detector is not ready to process frames.")
            if browser_session_id is not None:
                with self._condition:
                    if (self._source != "browser" or browser_session_id != self._browser_session_id
                            or self._status["state"] != "running"):
                        raise RuntimeError("This browser camera session is no longer active.")
            pipeline = self._pipeline
            detector = pipeline["detector"]
            registry = pipeline["registry"]
            monitor = pipeline["monitor"]
            loiter = pipeline["loiter"]
            logger = pipeline["logger"]
            clock = pipeline["clock"]
            clock.update(frame_index)
            inference_started = time.perf_counter()
            detections = detector.track(frame, config.TRACKER_PATH, config.TRACK_LOW_CONF)
            now = time.perf_counter()
            previous_inference = pipeline["previous_inference"]
            instant = (0 if previous_inference is None else
                       min(5.0, 1 / max(inference_started - previous_inference, 1e-6)))
            inference_fps = (instant if pipeline["inference_fps"] is None else
                             0.8 * pipeline["inference_fps"] + 0.2 * instant)
            inference_fps = min(5.0, inference_fps)
            pipeline["previous_inference"] = inference_started
            pipeline["inference_fps"] = inference_fps

            registry.update(detections, clock.now)
            height, width = frame.shape[:2]
            zone_config = self.get_zone_config()
            restricted = [to_pixels(p, width, height) for p in zone_config["restricted"]]
            monitoring = [to_pixels(p, width, height) for p in zone_config["monitoring"]]
            events = monitor.update(detections, restricted, monitoring, height,
                                   registry.records, clock.wall, zone_config["names"])
            with self._condition:
                blocked = self._blocked_hours
            events += blocked_hours_events(events, blocked)
            events += loiter.update(detections, monitor.states, clock.now, clock.wall,
                                    zone_config["names"])
            for event in events:
                with self._log_lock:
                    logger.log(event, clock.now)
                pipeline["banners"].append((event.banner, event.kind, now + 4))
            pipeline["banners"] = [banner for banner in pipeline["banners"] if banner[2] > now]
            boxes = []
            for detection in detections:
                state = monitor.states[detection.track_id]
                color = "#f47779" if state.inside else "#76c990" if state.near else "#eaf1f3"
                boxes.append({
                    "box": list(detection.box),
                    "track_id": detection.track_id,
                    "confidence": round(detection.confidence, 3),
                    "label": state.label,
                    "color": color,
                })
            banners = [{"text": text, "kind": kind} for text, kind, _ in pipeline["banners"][-3:]]
            overlay = {
                "frame_width": width,
                "frame_height": height,
                "inference_fps": round(inference_fps, 1) if inference_fps else None,
                "people_visible": registry.current_count,
                "zones": {kind: zone_config[kind] for kind in ("restricted", "monitoring")},
                "zone_names": zone_config["names"],
                "boxes": boxes,
                "banners": banners,
            }
            preview_overlay = {
                **overlay,
                "detections": copy.deepcopy(detections),
                "states": copy.deepcopy(monitor.states),
            }
            with self._overlay_lock:
                self._overlay = preview_overlay
            with self._condition:
                self._status.update({
                    "camera_connected": True,
                    "fps": round(inference_fps, 1) if inference_fps else None,
                    "inference_fps": round(inference_fps, 1) if inference_fps else None,
                    "people_visible": registry.current_count,
                    "frame_width": width,
                    "frame_height": height,
                })
                self._condition.notify_all()
            return overlay


def validate_zones(zones):
    """Validate normalized zone polygons before writing the shared file."""
    required = {"restricted", "monitoring"}
    if (not isinstance(zones, dict) or not required.issubset(zones)
            or set(zones) - required - {"names"}):
        raise ValueError("Zones must contain restricted and monitoring polygon lists.")
    result = {}
    for kind in ("restricted", "monitoring"):
        polygons = zones[kind]
        if not isinstance(polygons, list):
            raise ValueError(f"{kind.capitalize()} zones must be a list of polygons.")
        result[kind] = []
        for polygon in polygons:
            if not isinstance(polygon, list) or len(polygon) < 3:
                raise ValueError("Every zone polygon needs at least 3 points.")
            points = []
            for point in polygon:
                if not isinstance(point, (list, tuple)) or len(point) != 2:
                    raise ValueError("Each zone point must contain normalized x and y coordinates.")
                x, y = point
                if (isinstance(x, bool) or isinstance(y, bool)
                        or not isinstance(x, (int, float)) or not isinstance(y, (int, float))
                        or not math.isfinite(x) or not math.isfinite(y)
                        or not 0 <= x <= 1 or not 0 <= y <= 1):
                    raise ValueError("Zone coordinates must be finite numbers between 0 and 1.")
                points.append((float(x), float(y)))
            area = abs(sum(
                x1 * y2 - x2 * y1
                for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
            ))
            if area <= 1e-9:
                raise ValueError("Zone polygon points must enclose a non-zero area.")
            result[kind].append(points)
    return result


def validate_zone_names(names, zones):
    if names is None:
        return {kind: [zone_name(kind, index) for index in range(len(zones[kind]))]
                for kind in ("restricted", "monitoring")}
    if not isinstance(names, dict) or set(names) != {"restricted", "monitoring"}:
        raise ValueError("Zone names must contain restricted and monitoring name lists.")
    validated = {}
    for kind in ("restricted", "monitoring"):
        entries = names[kind]
        if not isinstance(entries, list) or len(entries) != len(zones[kind]):
            raise ValueError(f"Provide exactly one name for every {kind} zone.")
        validated[kind] = []
        for index, name in enumerate(entries):
            if not isinstance(name, str) or not name.strip() or len(name.strip()) > 48:
                raise ValueError("Zone names must contain 1 to 48 characters.")
            validated[kind].append(name.strip())
        if len({name.casefold() for name in validated[kind]}) != len(validated[kind]):
            raise ValueError(f"{kind.capitalize()} zone names must be unique.")
    return validated
