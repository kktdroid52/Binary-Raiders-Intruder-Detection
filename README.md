# 🛡️ Binary Raiders — AI-Based Intruder Detection System

An AI-powered monitoring system designed to detect people, track their movement, and identify suspicious activity around restricted areas using computer vision.

Developed for **DOOMSNIGHT 2026 — ML Sprint** by Team Binary Raiders.

---

## 🚀 Project Overview

The AI-Based Intruder Detection System uses real-time object detection and tracking to monitor designated areas.

It detects people, assigns tracking IDs, monitors restricted zones, and generates alerts when predefined security conditions are triggered.

The system also provides a web-based dashboard where users can monitor activity, manage zones, review events, and generate reports.

## ✨ Key Features

- **AI Person Detection:** Detects people using YOLO11n.
- **Object Tracking:** Tracks detected people using ByteTrack.
- **Restricted Zone Monitoring:** Detects entry into and exit from designated restricted areas.
- **Loitering Detection:** Identifies prolonged presence in configured monitoring zones.
- **Scheduled Monitoring:** Supports configurable blocked hours, including overnight schedules.
- **Real-Time Dashboard:** Web interface for monitoring detection activity and system events.
- **Browser Camera Support:** Allows users to provide camera access through their browser with explicit permission.
- **Event Logging:** Stores events in CSV format.
- **Excel Reports:** Generates downloadable reports using OpenPyXL.
- **Zone Management:** Supports creating and managing monitoring zones.

## 🧠 How It Works

1. Camera provides video frames to the application.
2. YOLO11n detects people.
3. ByteTrack assigns and maintains tracking IDs.
4. The monitoring engine checks detected positions against configured zones and schedules.
5. Relevant events are identified.
6. Events are recorded and displayed on the dashboard.
7. Users can review event history and export reports.

**Note:** Alerts support human review and do not independently establish malicious intent.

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
├── main.py
├── wsgi.py
├── config.py
├── requirements.txt
├── zones.json
├── models/
├── src/
├── templates/
├── static/
├── tests/
├── tools/
└── README.md
```

## ⚙️ Installation and Setup

### Prerequisites

- Python 3.12 recommended
- Git
- Webcam for local camera testing
- Internet connection

### 1. Clone the Repository

```bash
git clone https://github.com/kktdroid52/Binary-Raiders-Intruder-Detection.git
cd Binary-Raiders-Intruder-Detection
```

### 2. Create a Virtual Environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install PyTorch

Install a compatible PyTorch build using the official instructions:

https://pytorch.org/get-started/locally/

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Run the Dashboard

```bash
python main.py --dashboard
```

Open the local address displayed in the terminal.

## 🌐 Live Demo

**Deployed Application:**

https://binary-raiders-intruder-detection.onrender.com/

The dashboard supports browser-based camera access. Users must explicitly grant camera permission before starting monitoring.

*Note: The free hosting service may take some time to wake up after inactivity.*

## 📦 GitHub Repository

https://github.com/kktdroid52/Binary-Raiders-Intruder-Detection

## 🧪 Testing

Run the automated test suite:

```bash
python -m pytest tests/ -v
```

## 🔒 Privacy and Responsible Use

- Camera access requires user permission.
- Monitoring should be used only in authorized environments.
- Alerts are intended for human review.
- The system is not an autonomous decision-making authority.

## 👥 Team Binary Raiders

**Event:** DOOMSNIGHT 2026 — ML Sprint

**Problem Statement:** Tier 1 — AI-Based Intruder Detector

## 🎯 Project Goal

Our goal is to demonstrate how computer vision and object tracking can support smarter monitoring of restricted areas through automated detection, event logging, and an intuitive dashboard.

---

**Built with Python, Computer Vision, and Teamwork.**

⭐ If you find this project interesting, consider giving the repository a star!
