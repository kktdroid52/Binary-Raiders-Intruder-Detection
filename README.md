# Binary Raiders: AI-Based Intruder Detector

DOOMSNIGHT 2026, Tier 1, Problem 04.

Traditional surveillance relies on people watching footage. This app watches a
webcam, tracks people and reports when they enter or leave a restricted area.

## Working now
- Person detection (pretrained YOLO11n)
- Tracking IDs (ByteTrack)
- Restricted and monitoring zones, entry and exit events
- Loitering review alert (default 30 s in a monitoring zone, once per stay)
- Blocked-hours review alert (default 22:00-06:00, local time)
- CSV alert log in `logs/alerts.csv` (latest 1000 rows, no images)

## Planned
Activity classifier, snapshots and SQLite, dashboard, evaluation.

## Setup (Windows PowerShell, 64-bit Python 3.12)

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install torch==2.6.0 torchvision==0.21.0
    python -m pip install -r requirements.txt

For an NVIDIA GPU, add this to the torch line:
`--index-url https://download.pytorch.org/whl/cu124`

## Run

    python main.py --conf 0.65
    python main.py --conf 0.65 --draw-zones
    python main.py --conf 0.65 --loiter-seconds 5 --blocked-hours 00:00-23:59

Settings (loiter time, grace period, blocked hours, log size) are in `config.py`.

Press q or Esc to quit.

## Local dashboard

Install the requirements as above, then launch the web dashboard:

    python main.py --dashboard

Open `http://127.0.0.1:5000`. Choose **Start Camera** to grant browser camera
permission. The browser preview targets 30 FPS while resized JPEG inference
frames (up to 640x480) are sent at no more than 5 FPS; one camera session runs
at a time. Stop Camera releases the browser tracks and ends that session.
Browser camera access on a deployed site requires HTTPS. If live CPU inference
falls behind, upload an MP4, AVI, MOV, or MKV clip; it uses the same detector,
tracker, zone and event pipeline. Webcam frames are processed in memory and are
not saved as footage.

Local runs bind to loopback. The default `python main.py` command continues to
launch the original OpenCV interface. When Railway sets `PORT`, Flask binds to
`0.0.0.0` behind Railway's HTTPS proxy. Set the Railway start command to
`python main.py --dashboard`.

For persistent Railway data, mount a volume at `/app/data` and set
`BINARY_RAIDERS_DATA_DIR=/app/data`. The initial `zones.json` is copied into the
volume on first use; event logs and blocked-hours settings are written there.
Railway's documented plan limits list CPU and memory but do not guarantee a GPU;
the Free plan's published ceiling (1 vCPU, 0.5 GB RAM) is not sufficient for a
reliable PyTorch/YOLO deployment. Larger plans allow higher CPU/RAM limits, but
real-time throughput must be checked on the selected service. Use a sufficiently
provisioned CPU service for live inference, or upload a clip if the live feed
cannot maintain its target rate. Install CPU-only PyTorch in the deployment
image unless you have separately provisioned a supported GPU runtime.

## Test

    python -m unittest discover -v

## Limitations
- Alerts are review indicators, not proof of wrongdoing. A person decides what they mean.
- A new tracking ID restarts the loitering timer.
- Blocked hours use this computer's clock and timezone.
- Feet must be visible for zone checks.
- Tracking IDs can change after occlusion and are not identity recognition.
- Someone first seen inside a zone is shown as inside but raises no entry event.
- A prototype, not a real security system.
