# 🛡️ Binary Raiders — AI-Based Intruder Detection System

An AI-powered monitoring system designed to detect people, track their movements, and identify predefined security events around restricted areas using computer vision.

Developed by **Team Binary Raiders** for **DOOMSNIGHT 2026 — ML Sprint**.

---

## 🚀 Project Overview

The AI-Based Intruder Detection System uses real-time object detection and tracking to monitor designated areas.

It detects people, assigns unique tracking IDs, monitors restricted zones, and generates alerts when predefined monitoring conditions are triggered.

The system also provides a web-based dashboard where users can monitor activity, manage zones, review events, and generate reports.

## ⚠️ Deployment Status

**The online demo is temporarily unavailable.**

Our Render-hosted application experienced a server memory-limit issue, which caused the service to restart and interrupted the live deployment.

The local application remains available and can be installed and run on a compatible computer by following the instructions below.

We apologize for the inconvenience. The source code and demonstration video are available for review.

---

## ✨ Key Features

- **AI Person Detection:** Detects people using Ultralytics YOLO11n.
- **Object Tracking:** Tracks detected people using ByteTrack and assigns tracking IDs.
- **Restricted Zone Monitoring:** Detects entry into and exit from designated restricted areas.
- **Loitering Detection:** Identifies prolonged presence in configured monitoring zones.
- **Scheduled Monitoring:** Supports configurable blocked hours, including overnight schedules.
- **Real-Time Dashboard:** Web interface for monitoring detection activity and system events.
- **Browser Camera Support:** Allows users to provide webcam access through their browser with explicit permission.
- **Event Logging:** Stores detected events in CSV format.
- **Excel Reports:** Generates downloadable reports using OpenPyXL.
- **Zone Management:** Supports creating and managing monitoring zones.

## 🧠 How It Works

1. A webcam provides video frames to the application.
2. YOLO11n detects people in the video.
3. ByteTrack assigns and maintains unique tracking IDs.
4. The monitoring engine checks detected positions against configured zones and schedules.
5. Relevant events, such as restricted-zone entry, exit, or loitering, are identified.
6. Events are recorded and displayed on the dashboard.
7. Users can review event history and export reports.

**Note:** Alerts support human review and do not independently establish malicious intent.

## 🎥 Project Demonstration

Watch our DOOMSNIGHT 2026 project pitching and demonstration video:

▶️ **[Watch the Binary Raiders Project Demo](https://drive.google.com/file/d/1Gp38aUJp2HWr02U-T-9DS9T30PrjWqjP/view?usp=sharing)**

---

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python 3.12 |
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
├── src/
├── templates/
├── static/
├── tests/
├── tools/
│
└── README.md
```

---

# ⚙️ Installation and Setup

Follow these instructions to install and run the project locally on Windows.

## 1. System Requirements

Recommended environment:

| Component | Requirement |
|---|---|
| Operating System | Windows 10/11 |
| Python | Python 3.12 |
| RAM | 8 GB recommended |
| Camera | Webcam |
| Storage | Sufficient space for dependencies and model files |
| Internet | Required for initial installation and model download |

A dedicated NVIDIA GPU is not mandatory, but compatible hardware acceleration can improve inference performance.

## 2. Install Python 3.12

Download Python 3.12 from:

https://www.python.org/downloads/

During installation:

- Enable **Add Python to PATH**.
- Complete the installation.
- Open PowerShell and verify:

```powershell
py -3.12 --version
```

You should see Python 3.12.x.

## 3. Install Git

Download Git:

https://git-scm.com/downloads

Complete the installation using the default settings.

Verify:

```powershell
git --version
```

## 4. Clone the Repository

Open PowerShell or the VS Code terminal.

Run:

```powershell
git clone https://github.com/kktdroid52/Binary-Raiders-Intruder-Detection.git
```

Navigate into the project folder:

```powershell
cd Binary-Raiders-Intruder-Detection
```

## 5. Create a Virtual Environment

Create a dedicated Python environment:

```powershell
py -3.12 -m venv .venv312
```

Activate it:

```powershell
.\.venv312\Scripts\Activate.ps1
```

If PowerShell blocks activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate again:

```powershell
.\.venv312\Scripts\Activate.ps1
```

## 6. Upgrade pip

```powershell
python -m pip install --upgrade pip
```

## 7. Install PyTorch

Install the CPU-compatible PyTorch build:

```powershell
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

This provides a compatible starting point without requiring an NVIDIA GPU.

## 8. Install Project Dependencies

Install the remaining dependencies:

```powershell
pip install -r requirements.txt
```

Wait until installation finishes successfully.

## 9. Run the Application

Start the project:

```powershell
python main.py
```

Check the terminal for the local Flask dashboard address.

Open your browser and visit:

```text
http://127.0.0.1:5000
```

If the terminal displays a different local address or port, use that address instead.

---

## 🎮 How to Use the Application

### Step 1 — Open the Dashboard

Launch the application and open the dashboard in your browser.

### Step 2 — Start Live Monitoring

Navigate to Live Monitoring.

Allow browser camera permission when prompted and click **Start Camera**.

### Step 3 — Configure Restricted Zones

Open Zone Management and create polygon-based monitoring zones using the available editor.

Save your configured zones.

### Step 4 — Test Detection

Move in front of the webcam and observe how the system detects and tracks people.

When a tracked person enters or exits a configured restricted zone, the system generates the corresponding event.

### Step 5 — Review Events

Open Event History to review recorded monitoring events.

### Step 6 — Generate Reports

Navigate to Reports to generate and export event records in Excel format.

---

## 🧪 Testing

Run the automated test suite:

```powershell
python -m pytest tests/ -v
```

---

## 🔧 Troubleshooting

| Problem | Suggested Solution |
|---|---|
| Python not recognized | Reinstall Python 3.12 and enable PATH |
| Virtual environment activation fails | Use the PowerShell execution policy command above |
| Module not found | Activate `.venv312` and install `requirements.txt` |
| Camera permission denied | Allow camera access in browser settings |
| Camera unavailable | Close other applications using the webcam |
| Model download fails | Check your internet connection |
| Application is slow | Close unnecessary applications and use a smaller inference image size if supported |

---

## 🔒 Privacy and Responsible Use

- Camera access requires explicit user permission.
- Monitoring should only be performed in authorized environments.
- Alerts are intended for human review.
- The system is not an autonomous decision-making authority.
- Camera footage should be handled responsibly.

---

## 🔮 Future Scope

- Integration of multiple cameras for simultaneous monitoring.
- Centralized monitoring of multiple locations.
- Improved zone configuration and monitoring capabilities.
- Further optimization for resource-constrained deployment environments.

**Current prototype:** Uses a standard webcam as its video input source instead of dedicated CCTV cameras.

---

## 👥 Team Binary Raiders

**Event:** DOOMSNIGHT 2026 — ML Sprint

**Problem Statement:** Tier 1 — AI-Based Intruder Detector

**Project:** AI-Based Intruder Detection System

## 📦 Repository and Demo Links

- **GitHub Repository:** https://github.com/kktdroid52/Binary-Raiders-Intruder-Detection
- **Project Demo / Pitching Video:** https://drive.google.com/file/d/1Gp38aUJp2HWr02U-T-9DS9T30PrjWqjP/view?usp=sharing
- **Live Deployment:** Temporarily unavailable due to server memory-limit issues.

---

## 🎯 Project Goal

Our goal is to demonstrate how computer vision and object tracking can support smarter monitoring of restricted areas through automated detection, event logging, and an intuitive dashboard.

---

**Built with Python, Computer Vision, and Teamwork.**

⭐ If you find this project interesting, consider giving the repository a star!
