"""All settings live here."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("BINARY_RAIDERS_DATA_DIR") or BASE_DIR)
MODEL_PATH = BASE_DIR / "models" / "yolo11n.pt"  # downloaded on first run
CAMERA_INDEX = 0
FRAME_WIDTH = 1280
FRAME_HEIGHT = 720
CONFIDENCE = 0.5
IMAGE_SIZE = 640
PERSON_CLASS_ID = 0

# Milestone 2: tracking
TRACK_LOW_CONF = 0.1      # weak boxes may keep an existing ID alive, not start one
TRACK_BUFFER = 90         # frames ByteTrack remembers a lost person
FORGET_AFTER = 10.0       # seconds before our own record of an ID is deleted
TRACKER_PATH = BASE_DIR / "bytetrack_custom.yaml"

# Milestone 3: zones
ZONES_PATH = DATA_DIR / "zones.json"
EDGE_MARGIN = 10      # pixels around the boundary where state does not change
CONFIRM_FRAMES = 3    # frames a new state must hold before it counts
FEET_HIDDEN_PX = 5    # box this close to the frame bottom means feet are cut off

# Milestone 4: loitering, blocked hours, alert log
LOITER_SECONDS = 30.0         # time in a monitoring zone before a review alert
LOITER_GRACE = 3.0            # seconds a person may vanish or flicker without resetting
BLOCKED_HOURS_ENABLED = True  # set False to turn the blocked-hours check off
BLOCKED_START = "22:00"       # 24-hour HH:MM, local time of this computer
BLOCKED_END = "06:00"         # may be earlier than start (crosses midnight)
BLOCKED_HOURS_PATH = DATA_DIR / "blocked_hours.json"
LOG_PATH = DATA_DIR / "logs" / "alerts.csv"
MAX_LOG_ROWS = 1000           # oldest rows are dropped beyond this
DUPLICATE_WINDOW = 2.0        # seconds: same event type + ID is logged once
REPORT_DIR = DATA_DIR / "reports"  # Excel reports are saved here
