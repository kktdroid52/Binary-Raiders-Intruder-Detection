"""Loopback-only Flask dashboard for the existing intruder detector."""
import io
import os
import tempfile
import threading
from datetime import date
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, Response, jsonify, render_template, request, send_file

import config
from src.engine import MonitorEngine
from src.monitor import BLOCKED, ENTERED, EXITED, LOITERING
from src.report import ReportError, filter_events

EVENT_TYPES = (ENTERED, EXITED, LOITERING, BLOCKED)


def create_app(engine=None):
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024
    monitor = engine or MonitorEngine()
    report_lock = threading.Lock()
    app.config["monitor_engine"] = monitor

    @app.get("/")
    def dashboard():
        return render_template("dashboard.html")

    @app.get("/api/status")
    def status():
        try:
            return jsonify(monitor.get_status())
        except ReportError as error:
            return jsonify(error=str(error)), 500

    @app.route("/api/settings/blocked-hours", methods=["GET", "PUT"])
    def blocked_hours_settings():
        if request.method == "GET":
            return jsonify(monitor.get_blocked_hours_settings())
        payload = request.get_json(silent=True)
        if payload is None:
            return jsonify(error="Request body must be valid JSON."), 400
        try:
            return jsonify(monitor.update_blocked_hours_settings(payload))
        except (ValueError, OSError) as error:
            return jsonify(error=str(error)), 400

    @app.post("/api/monitoring/start")
    def start_monitoring():
        try:
            return jsonify(monitor.start()), 202
        except RuntimeError as error:
            return jsonify(error=str(error)), 409

    @app.post("/api/browser/start")
    def start_browser_camera():
        try:
            return jsonify(monitor.start_browser()), 202
        except RuntimeError as error:
            return jsonify(error=str(error)), 409

    @app.post("/api/browser/frame")
    def browser_frame():
        if request.mimetype != "image/jpeg":
            return jsonify(error="Send a JPEG frame with Content-Type image/jpeg."), 415
        contents = request.get_data(cache=False)
        if not contents:
            return jsonify(error="The JPEG frame is empty."), 400
        if len(contents) > 2 * 1024 * 1024:
            return jsonify(error="JPEG frames must be smaller than 2 MB."), 413
        frame = cv2.imdecode(np.frombuffer(contents, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return jsonify(error="The request did not contain a valid JPEG frame."), 400
        try:
            overlay = monitor.process_browser_frame(request.headers.get("X-Session-ID", ""), frame)
            return jsonify(overlay)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except RuntimeError as error:
            return jsonify(error=str(error)), 409
        except ReportError as error:
            return jsonify(error=str(error)), 500

    @app.post("/api/browser/stop")
    def stop_browser_camera():
        session_id = request.headers.get("X-Session-ID", "")
        if not monitor.stop_browser(session_id):
            return jsonify(error="This browser camera session is not active."), 409
        return jsonify(stopped=True)

    @app.post("/api/browser/metrics")
    def browser_metrics():
        session_id = request.headers.get("X-Session-ID", "")
        payload = request.get_json(silent=True) or {}
        monitor.update_browser_display_fps(session_id, payload.get("display_fps"))
        return jsonify(accepted=True)

    @app.post("/api/monitoring/upload")
    def upload_video():
        uploaded = request.files.get("video")
        if uploaded is None or not uploaded.filename:
            return jsonify(error="Choose a video file to upload."), 400
        suffix = Path(uploaded.filename).suffix.lower()
        if suffix not in {".mp4", ".avi", ".mov", ".mkv"}:
            return jsonify(error="Use an MP4, AVI, MOV, or MKV video."), 400
        with tempfile.NamedTemporaryFile(prefix="binary-raiders-upload-", suffix=suffix,
                                         delete=False) as temp_file:
            video_path = temp_file.name
        try:
            uploaded.save(video_path)
            return jsonify(monitor.start_video(video_path)), 202
        except (RuntimeError, OSError) as error:
            Path(video_path).unlink(missing_ok=True)
            return jsonify(error=str(error)), 409

    @app.post("/api/monitoring/stop")
    def stop_monitoring():
        if monitor.get_status().get("input_source") == "browser":
            return jsonify(error="Use the owning browser session to stop its camera."), 409
        stopped = monitor.stop()
        return jsonify({"stopped": stopped, "status": monitor.get_status()}), 200 if stopped else 202

    @app.get("/video_feed")
    def video_feed():
        def frames():
            frame_id = 0
            while True:
                next_id, jpeg = monitor.wait_for_frame(frame_id, timeout=10.0)
                if next_id <= frame_id:
                    status = monitor.get_status()
                    if status["state"] in ("stopped", "error"):
                        break
                    continue
                if jpeg is None:
                    status = monitor.get_status()
                    if status["state"] in ("stopped", "error"):
                        break
                    continue
                frame_id = next_id
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                       + str(len(jpeg)).encode("ascii") + b"\r\n\r\n" + jpeg + b"\r\n")

        return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame",
                        headers={"Cache-Control": "no-store, no-cache, must-revalidate"})

    @app.get("/api/frame")
    def latest_frame():
        frame_id, jpeg = monitor.wait_for_frame(timeout=0)
        if jpeg is None:
            return jsonify(error="No camera frame is available. Start monitoring first."), 409
        return Response(jpeg, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/zones/frame")
    def zone_frame():
        try:
            return Response(monitor.calibration_frame(), mimetype="image/jpeg",
                            headers={"Cache-Control": "no-store"})
        except RuntimeError as error:
            return jsonify(error=str(error)), 409

    @app.get("/api/events")
    def events():
        try:
            start = _parse_date(request.args.get("start"), "start")
            end = _parse_date(request.args.get("end"), "end")
            event_types = request.args.getlist("type") or None
            if event_types and any(kind not in EVENT_TYPES for kind in event_types):
                return jsonify(error="One or more event types are invalid."), 400
            if start and end and start > end:
                return jsonify(error="Start date must not be after end date."), 400

            all_events, skipped = monitor.get_events()
            matched = filter_events(all_events, start, end, event_types)
            search = request.args.get("search", "").strip().casefold()
            if search:
                matched = [event for event in matched if search in " ".join((
                    event.timestamp.isoformat(), event.event_type, str(event.track_id),
                    event.zone, event.status, event.description,
                )).casefold()]
            matched.sort(key=lambda event: event.timestamp, reverse=True)
            page = max(1, _parse_int(request.args.get("page"), 1))
            per_page = min(100, max(1, _parse_int(request.args.get("per_page"), 25)))
            total = len(matched)
            start_at = (page - 1) * per_page
            return jsonify({
                "events": [_event_dict(event) for event in matched[start_at:start_at + per_page]],
                "page": page,
                "per_page": per_page,
                "total": total,
                "skipped_rows": skipped,
            })
        except (ValueError, ReportError) as error:
            return jsonify(error=str(error)), 400

    @app.delete("/api/events/<int:record_id>")
    def delete_event(record_id):
        try:
            monitor.delete_event(record_id)
            return jsonify(deleted=True, record_id=record_id)
        except IndexError as error:
            return jsonify(error=str(error)), 404
        except (OSError, ReportError) as error:
            return jsonify(error=str(error)), 500

    @app.delete("/api/events")
    def clear_events():
        try:
            deleted = monitor.clear_events()
            return jsonify(cleared=True, deleted=deleted)
        except (OSError, ReportError) as error:
            return jsonify(error=str(error)), 500

    @app.route("/api/zones", methods=["GET", "PUT"])
    def zones():
        if request.method == "GET":
            try:
                return jsonify(monitor.reload_zones())
            except (RuntimeError, OSError) as error:
                return jsonify(error=str(error)), 400
        payload = request.get_json(silent=True)
        if payload is None:
            return jsonify(error="Request body must be valid JSON."), 400
        try:
            monitor.set_zones(payload)
            return jsonify(monitor.get_zone_config())
        except (ValueError, OSError) as error:
            return jsonify(error=str(error)), 400

    @app.get("/api/reports/export")
    def export_excel():
        try:
            start = _parse_date(request.args.get("start"), "start")
            end = _parse_date(request.args.get("end"), "end")
            event_types = request.args.getlist("type") or None
            if event_types and any(kind not in EVENT_TYPES for kind in event_types):
                return jsonify(error="One or more event types are invalid."), 400
            if start and end and start > end:
                return jsonify(error="Start date must not be after end date."), 400
            with report_lock, tempfile.TemporaryDirectory(prefix="binary-raiders-report-") as temp_dir:
                path = monitor.export_report(temp_dir, start, end, event_types)
                report_bytes = path.read_bytes()
            return send_file(io.BytesIO(report_bytes), mimetype=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                as_attachment=True, download_name=path.name)
        except (ValueError, ReportError) as error:
            return jsonify(error=str(error)), 400

    return app


def _parse_date(value, label):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{label.capitalize()} date must use YYYY-MM-DD format.")


def _parse_int(value, default):
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        raise ValueError("Page and page size must be whole numbers.")


def _event_dict(event):
    return {
        "event_id": event.record_id,
        "timestamp": event.timestamp.isoformat(timespec="seconds"),
        "tracking_id": event.track_id,
        "event_type": event.event_type,
        "zone": event.zone,
        "status": event.status,
        "description": event.description,
        "duration_s": event.duration,
    }


def run_dashboard():
    app = create_app()
    port = int(os.environ.get("PORT", "5000"))
    host = "0.0.0.0" if os.environ.get("PORT") or os.environ.get("RAILWAY_ENVIRONMENT") else "127.0.0.1"
    print(f"[INFO] Dashboard available on {host}:{port}")
    try:
        app.run(host=host, port=port, threaded=True, use_reloader=False)
    finally:
        app.config["monitor_engine"].stop()


if __name__ == "__main__":
    run_dashboard()