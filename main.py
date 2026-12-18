"""Milestone 4: zones, loitering, blocked hours and alert log (--no-track gives Milestone 1). Press q or Esc to quit."""
import argparse
import sys
import time

import cv2

import config
from src.camera import Camera, StillSource, StreamEnded, VideoFile
from src.clock import LiveClock, VideoClock, parse_clock_arg
from src.detector import PersonDetector, pick_device
from src.drawing import draw_detections, draw_status
from src.drawing import draw_banners, draw_zone_areas, draw_zone_tracks
from src.alert_log import AlertLogger
from src.loiter import LoiterTracker
from src.schedule import blocked_hours_events, build_blocked_hours
from src.monitor import ZoneMonitor
from src.zone_editor import draw_zones
from src.zones import load_zones, save_zones, to_pixels
from src.tracking import TrackRegistry, write_tracker_config

WINDOW = "Binary Raiders - Intruder Detector"


def parse_args():
    parser = argparse.ArgumentParser(description="Person detection from a webcam")
    parser.add_argument("--device", choices=["auto", "gpu", "cpu"], default="auto")
    parser.add_argument("--camera", type=int, default=config.CAMERA_INDEX)
    parser.add_argument("--conf", type=float, default=config.CONFIDENCE)
    parser.add_argument("--no-track", action="store_true")
    parser.add_argument("--video", default=None,
                        help="play a video file instead of the webcam (overrides --camera)")
    parser.add_argument("--clock", default=None,
                        help="pretend the run starts at this local time, e.g. 23:15")
    parser.add_argument("--draw-zones", action="store_true")
    parser.add_argument("--loiter-seconds", type=float, default=config.LOITER_SECONDS)
    parser.add_argument("--blocked-hours", default=None,
                        help="override blocked hours for this run, e.g. 22:00-06:00")
    parser.add_argument("--dashboard", action="store_true",
                        help="run the local web dashboard instead of the OpenCV window")
    return parser.parse_args()


def run(args):
    device = pick_device(args.device)
    print(f"[INFO] Device: {device}")
    print("[INFO] Loading model...")
    config.MODEL_PATH.parent.mkdir(exist_ok=True)
    detector = PersonDetector(config.MODEL_PATH, device, args.conf,
                              config.IMAGE_SIZE, config.PERSON_CLASS_ID)
    registry = TrackRegistry(config.FORGET_AFTER)
    if not args.no_track:
        write_tracker_config(config.TRACKER_PATH, args.conf,
                             config.TRACK_LOW_CONF, config.TRACK_BUFFER)
    start_wall = parse_clock_arg(args.clock) if args.clock else None
    if args.video:
        camera = VideoFile(args.video)
        clock = VideoClock(camera.fps, start_wall)
        print(f"[INFO] Video: {args.video} | {camera.fps:.1f} FPS | {camera.total_frames} frames."
              " Timers follow video time. Press q or Esc to quit.")
    else:
        camera = Camera(args.camera, config.FRAME_WIDTH, config.FRAME_HEIGHT)
        clock = LiveClock(start_wall)
        print("[INFO] Camera opened. Press q or Esc to quit.")
    if args.draw_zones:
        if args.video:  # draw on the first frame, then play from the start
            first = camera.read()
            camera.release()
            drawn = draw_zones(StillSource(first), WINDOW)
            camera = VideoFile(args.video)
        else:
            drawn = draw_zones(camera, WINDOW)
        if drawn:
            save_zones(config.ZONES_PATH, drawn)
            print("[INFO] Zones saved to zones.json")
        else:
            print("[INFO] Drawing cancelled, keeping old zones.")
    zones = load_zones(config.ZONES_PATH)
    monitor = ZoneMonitor(config.EDGE_MARGIN, config.CONFIRM_FRAMES, config.FEET_HIDDEN_PX)
    loiter = LoiterTracker(args.loiter_seconds, config.LOITER_GRACE)
    blocked = build_blocked_hours(config.BLOCKED_HOURS_ENABLED, config.BLOCKED_START,
                                  config.BLOCKED_END, args.blocked_hours)
    logger = AlertLogger(config.LOG_PATH, config.MAX_LOG_ROWS, config.DUPLICATE_WINDOW)
    print(f"[INFO] Loitering after {args.loiter_seconds:g} s | blocked hours: "
          + (f"{blocked.start:%H:%M}-{blocked.end:%H:%M}" if blocked.enabled else "off")
          + f" | log: {config.LOG_PATH}")
    banners = []  # (text, kind, expires_at)
    previous, fps, last_count = time.perf_counter(), 0.0, None
    ui_now = previous
    try:
        while True:
            try:
                frame = camera.read()
            except StreamEnded:
                print("[INFO] Video finished.")
                break
            clock.update(getattr(camera, "frame_index", None))
            if args.no_track:
                detections = detector.detect(frame)
            else:
                detections = detector.track(frame, config.TRACKER_PATH,
                                            config.TRACK_LOW_CONF)
            ui_now = time.perf_counter()  # real time: used for FPS and on-screen banners
            instant = 1.0 / max(ui_now - previous, 1e-6)
            fps = instant if fps == 0 else 0.9 * fps + 0.1 * instant
            previous = ui_now

            if args.no_track:
                if len(detections) != last_count:
                    last_count = len(detections)
                    print(f"[INFO] People in view: {last_count}")
                draw_detections(frame, detections)
                status = f"People: {len(detections)} | FPS: {fps:.1f} | {device}"
            else:
                for event in registry.update(detections, clock.now):
                    print(f"[TRACK] {event}")
                height, width = frame.shape[:2]
                restricted = [to_pixels(p, width, height) for p in zones["restricted"]]
                monitoring = [to_pixels(p, width, height) for p in zones["monitoring"]]
                events = monitor.update(detections, restricted, monitoring,
                                        height, registry.records, clock.wall)
                events += blocked_hours_events(events, blocked)
                events += loiter.update(detections, monitor.states, clock.now, clock.wall)
                for event in events:
                    print(event)
                    logger.log(event, clock.now)
                    banners.append((event.banner, event.kind, ui_now + 4))
                banners = [b for b in banners if b[2] > ui_now]
                extras = {}
                for det in detections:
                    seconds = loiter.elapsed(det.track_id, clock.now)
                    if seconds is not None and seconds >= 1:
                        extras[det.track_id] = f"in zone {seconds:.0f}s"
                draw_zone_areas(frame, restricted, monitoring)
                draw_zone_tracks(frame, detections, monitor.states, extras)
                draw_banners(frame, [(text, kind) for text, kind, _ in banners])
                status = (f"Tracked: {registry.current_count} | Lost: {registry.lost_count}"
                          f" | IDs created: {registry.total_ids} | FPS: {fps:.1f} | {device}")
            draw_status(frame, status)
            cv2.imshow(WINDOW, frame)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
            if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        camera.release()
        cv2.destroyAllWindows()
        print(f"[INFO] IDs created this run: {registry.total_ids}")
        print("[INFO] Camera released.")


if __name__ == "__main__":
    try:
        args = parse_args()
        if args.dashboard:
            from src.dashboard import run_dashboard
            run_dashboard()
        else:
            run(args)
    except KeyboardInterrupt:
        print("\n[INFO] Stopped by user.")
    except Exception as error:
        print(f"[ERROR] {type(error).__name__}: {error}")
        sys.exit(1)
