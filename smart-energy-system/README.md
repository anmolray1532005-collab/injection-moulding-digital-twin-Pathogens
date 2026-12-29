# Smart Energy Digital Twin

A real-time **Industrial Digital Twin & Energy Monitoring System** for an injection molding machine. It fuses telemetry from either a Python mock simulator, ROS2/Gazebo simulation topics, or hardware edge sensors (ESP32/IR cycle gate, DS18B20 temperature probe, OpenCV camera monitor), analyzes the live stream with rule-based safety thresholds and an ML engine (`IsolationForest` + `LinearRegression`), and pushes updates over WebSocket to a React dashboard.

---

## Architecture Overview

```mermaid
flowchart LR
    subgraph Sources ["1. Data Sources (Pick Any Combination)"]
        MOCK["Mock Controller<br/>simulation/mock_controller.py"]
        ROS["ROS2 / Gazebo<br/>ros2_simulator.py + ros2_bridge.py"]
        ESP["IR Cycle Gate (ESP32/Pi)<br/>sensors/ir_cycle_sensor.py"]
        DS["DS18B20 Cooling Sensor<br/>sensors/ds18b20_sensor.py"]
        CAM["OpenCV Motion Camera<br/>sensors/camera_monitor.py"]
    end

    subgraph Backend ["2. FastAPI Backend (port 8000)"]
        API["POST /data & POST /camera-status<br/>Data Fusion Layer"]
        ML["ML Engine (ml/predict.py)<br/>IsolationForest + LinearRegression"]
        PROC["Threshold & Status Engine<br/>backend/integration.py"]
        WS["WebSocket /ws"]
    end

    subgraph UI ["3. React + Vite Dashboard (port 5173)"]
        DASH["3-Tier Control Center<br/>Metrics, Waveform, Specs, Alerts, Process Load"]
    end

    MOCK --> API
    ROS --> API
    ESP -->|"Priority overlay (5s TTL)"| API
    DS -->|"Priority overlay (5s TTL)"| API
    CAM -->|"POST /camera-status"| API
    API --> PROC
    PROC <--> ML
    PROC --> WS
    WS --> DASH
```

---

## Folder Structure

```text
smart-energy-system/
├── backend/
│   ├── main.py              # FastAPI app, sensor fusion, REST & WebSocket endpoints
│   ├── models.py            # Pydantic schemas (ProcessData, MachineData, ProcessedMachineData)
│   ├── integration.py       # Derived metrics, safety thresholds, ML auto-training & alerts
│   └── requirements.txt     # Python dependencies
├── ml/
│   └── predict.py           # SmartEnergyMLPredictor (IsolationForest + LinearRegression)
├── simulation/
│   ├── mock_controller.py   # Standalone telemetry generator (no ROS2 required)
│   ├── ros2_simulator.py    # Mock ROS2 publisher for Gazebo-like topics
│   └── ros2_bridge.py       # ROS2 subscriber -> FastAPI HTTP bridge
├── sensors/
│   ├── ir_cycle_sensor.py   # IR gate edge detector (real Pi GPIO or built-in simulation)
│   ├── ds18b20_sensor.py    # 1-Wire cooling probe (real Pi sensor or fallback mock)
│   └── camera_monitor.py    # OpenCV MOG2 motion detector -> POST /camera-status
├── frontend/
│   ├── index.html
│   ├── package.json
│   └── src/
│       ├── App.jsx          # Header, status badges, WebSocket wiring
│       ├── index.css        # Light industrial dashboard styles
│       ├── hooks/useWebSocket.js
│       └── components/
│           ├── Dashboard.jsx       # 3-tier metrics, power chart, specs, alerts, processes
│           └── SimulationView.jsx  # Optional MJPEG camera/Gazebo stream view
├── start.ps1                # One-command Windows launcher (Backend + Simulator + Frontend)
├── .gitignore
└── README.md
```

> **Note on cleanup from the original GitHub snapshot:** `node_modules/`, `__pycache__/`, and the 26 MB `node.msi` installer were intentionally excluded and ignored via `.gitignore`.

---

## Quick Start (Local Demo — No Hardware or ROS2 Needed)

### 1. Install Dependencies

**Backend (Python 3.10+):**
```bash
pip install -r backend/requirements.txt
```

**Frontend (Node.js 18+):**
```bash
cd frontend
npm install
```

### 2. Run Everything

**Option A — One command on Windows PowerShell:**
```powershell
.\start.ps1
```

**Option B — Manual (3 terminals):**
```bash
# Terminal 1: FastAPI backend (port 8000)
python -m uvicorn backend.main:app --reload --port 8000

# Terminal 2: Telemetry simulator (1 Hz)
python simulation/mock_controller.py

# Terminal 3: React dashboard (port 5173)
cd frontend
npm run dev
```

Open **http://localhost:5173** in your browser. Interactive API docs are at **http://localhost:8000/docs**.

---

## API & WebSocket Reference

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/health` | `GET` | Server health, connected WebSocket clients, active sensor flags |
| `/data` | `POST` | Ingest raw or partial telemetry JSON (`source`: `simulation`, `esp32`, or `ds18b20`) |
| `/data` | `GET` | Fetch the latest fused & analyzed `ProcessedMachineData` snapshot |
| `/camera-status` | `POST` | Receive motion status (`Running` / `Idle`) from `sensors/camera_monitor.py` |
| `/ws` | `WS` | Real-time broadcast stream to the React dashboard (sends latest snapshot on connect) |

### Data Fusion Priority
1. **Base layer:** `simulation` (`mock_controller.py` or `ros2_bridge.py`).
2. **Hardware overlays (5-second timeout):** `esp32` (`cycle_type`, `time_taken`) and `ds18b20` (`cooling_temp`) override only their own fields without wiping out power/process data.

---

## Safety Thresholds & ML Behavior

| Metric | Rule / Warning | Critical Threshold |
| --- | --- | --- |
| Core Temperature | `180–200 °C` warning | `> 200 °C` (`Overheating detected`) |
| Cooling Delta (`temp - cooling_temp`) | — | `< 20 °C` (`Cooling system inefficient`) |
| Total Power Load | — | `≥ 40 kW` (`Power overload detected`) |
| Clamping Force | `700–800 kN` warning | `> 800 kN` (`Excessive clamping force`) |
| ML Anomaly Detection | Heuristic until 20 samples collected | Auto-trains `IsolationForest` + `LinearRegression` at 20 live samples |

> **Demo ML note:** For demonstration, `LinearRegression` fits a target of `0.92 × historical_power` (8% optimization target). Replace that target in `ml/predict.py` with measured optimal energy values for real production use.

---

## Optional: Running Additional Sensors or ROS2

```bash
# Simulated or real Raspberry Pi IR cycle gate
python sensors/ir_cycle_sensor.py

# Simulated or real DS18B20 cooling loop probe
python sensors/ds18b20_sensor.py

# Webcam motion detection (requires opencv-python)
python sensors/camera_monitor.py

# ROS2 / Gazebo pipeline (Linux / ROS2 environment with rclpy)
python simulation/ros2_simulator.py
python simulation/ros2_bridge.py
```

---

## Key Improvements Made During Reconstruction

1. **Fixed blank Tier 3 process breakdown:** Added `processes` (plus `source`, `ml_model_trained`, `camera_status`, `timestamp`) to `ProcessedMachineData` so the dashboard renders sub-process power bars properly.
2. **Fixed sensor fusion clobbering:** Partial hardware sensor scripts (`esp32`, `ds18b20`) now send only their own fields and merge cleanly without wiping out `processes` or `total_power`.
3. **Completed ML lifecycle:** Wired rolling live-sample auto-training (`MIN_SAMPLES_TO_TRAIN = 20`), surfaced `optimized_power_suggestion` and `ml_model_trained` in the UI, and fixed `total_power` extraction fallback in `ml/predict.py`.
4. **Added missing endpoints & safety:** Added `/health` and `/camera-status`, immediate WebSocket snapshot on connect, and safe disconnect handling.
5. **Fixed missing CSS & UI bugs:** Added missing styles for `.status-badge`, `.loading-state`, `.spinner`, fixed `font-weight: border` typo, normalized WebSocket CSS class names, and aligned temperature warning/critical colors with backend thresholds.
6. **Removed repo bloat & added setup tooling:** Excluded `node_modules/`, `__pycache__/`, and `node.msi`, and added `.gitignore`, `backend/requirements.txt`, `start.ps1`, and this `README.md`.
