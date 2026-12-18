# 🛡️ Binary Raiders — AI-Based Intruder Detection System

An AI-powered monitoring system designed to detect people, track their movement, and identify suspicious activity around restricted areas using computer vision.

Developed for **DOOMSNIGHT 2026 — ML Sprint** by Team Binary Raiders.

---

## 🚀 Project Overview

The AI-Based Intruder Detection System uses real-time object detection and tracking to monitor designated areas.

It detects people, assigns tracking IDs, monitors restricted zones, and generates alerts when predefined security conditions are triggered.

The system also provides a web-based dashboard where users can monitor activity, manage zones, review events, and generate reports.

## ✨ Key Features

- **AI Person Detection:** Detects people using the YOLO11n model.
- **Object Tracking:** Tracks detected people using ByteTrack with persistent tracking IDs.
- **Restricted Zone Monitoring:** Detects entry into and exit from designated restricted areas.
- **Loitering Detection:** Identifies people remaining in configured monitoring zones beyond a specified time threshold.
- **Scheduled Monitoring:** Supports configurable blocked hours, including overnight schedules.
- **Real-Time Dashboard:** Web interface for monitoring detection activity and system events.
- **Browser Camera Support:** Allows users to provide camera access through their browser with explicit permission.
- **Event Logging:** Stores detection and monitoring events in CSV format.
- **Excel Reports:** Generates downloadable Excel reports using OpenPyXL.
- **Zone Management:** Supports creating and managing monitoring zones.

## 🧠 How It Works

1. The camera provides video frames to the application.
2. YOLO11n detects people in the video.
3. ByteTrack assigns and maintains tracking IDs.
4. The monitoring engine checks detected positions against configured zones and schedules.
5. The system identifies relevant events such as restricted-zone entry or prolonged presence.
6. Events are recorded and displayed on the dashboard.
7. Users can review event history and export reports.

**Note:** Alerts are intended to support human review and do not independently establish malicious intent.

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Object Detection | Ultralytics YOLO11n |
| Computer Vision | OpenCV |
| Object Tracking | ByteTrack |
| Backend | Flask |
| Frontend | HTML, CSS, JavaScript |
| Event Storage | CSV |
| Report Generation | OpenPyXL |
| Deployment | Render |

## 🏗️ Project Structure

```text
Binary-Raiders-Intruder-Detection/
│
├── main.py
├── wsgi.py
├── config.py
├── requirements.txt
├── zones.json
│
├── models/
│   └── yolo11n.pt
│
├── src/
│   ├── camera.py
│   ├── detector.py
│   ├── drawing.py
│   ├── tracking.py
│   ├── zones.py
│   ├── zone_editor.py
│   ├── monitor.py
│   ├── engine.py
│   ├── dashboard.py
│   ├── alert_log.py
│   ├── report.py
│   ├── loiter.py
│   ├── schedule.py
│   └── clock.py
│
├── templates/
│   └── dashboard.html
│
├── static/
│   ├── dashboard.css
│   └── dashboard.js
│
├── tests/
├── tools/
├── .gitignore
└── README.md
```

## ⚙️ Installation and Setup

### Prerequisites

- Python 3.12 recommended
- Git
- A webcam for local camera testing
- Internet connection for installing dependencies and obtaining the model

### 1. Clone the Repository

```bash
git clone https://github.com/kktdroid52/Binary-Raiders-Intruder-Detection.git
```

```bash
cd Binary-Raiders-Intruder-Detection
```

### 2. Create a Virtual Environment

**Windows PowerShell:**

```powershell
py -3.12 -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install PyTorch

Install a compatible PyTorch build for your system using the official installation instructions:

https://pytorch.org/get-started/locally/

### 4. Install Project Dependencies

```bash
pip install -r requirements.txt
```

### 5. Run the Application

Start the web dashboard:

```bash
python main.py --dashboard
```

Open the local dashboard at the address displayed in the terminal.

## 🌐 Live Demo

**Deployed Application:** Add your Render deployment URL here.

The dashboard supports browser-based camera access. Users must explicitly grant camera permission in their browser before starting camera monitoring.

## 🔒 Privacy and Responsible Use

- Camera access requires user permission.
- Monitoring should be used only in authorized environments.
- Detection alerts are intended for human review.
- The system should not be treated as an autonomous decision-making authority.

## 🧪 Testing

The project includes automated tests covering core components such as:

- Event logging
- Dashboard functionality
- Monitoring engine
- Loitering logic
- Report generation
- Scheduling
- Video handling
- Zone management

Run the test suite:

```bash
python -m pytest tests/ -v
```

## 👥 Team Binary Raiders

**Team Name:** Binary Raiders

**Event:** DOOMSNIGHT 2026 — ML Sprint

**Problem Statement:** Tier 1 — AI-Based Intruder Detector

## 🎯 Project Goal

Our goal is to demonstrate how computer vision and object tracking can support smarter monitoring of restricted areas through automated detection, event logging, and a user-friendly dashboard.

---

**Built with Python, Computer Vision, and Teamwork.**

⭐ If you find this project interesting, consider giving the repository a star!
