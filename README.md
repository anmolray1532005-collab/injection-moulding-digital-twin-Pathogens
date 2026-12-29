# Injection Moulding Digital Twin

A real-time **Industrial Digital Twin & Smart Energy Monitoring System** for an injection molding machine.

It combines a **ROS 2 Jazzy + Gazebo Harmonic** 3D simulation (`injection_moulding_description`) with a **FastAPI** sensor-fusion & control backend, an **ML engine** (`IsolationForest` + `LinearRegression`), and a **React + Vite** dashboard featuring a live `960×540` Gazebo camera feed (with HUD overlay) and real-time bidirectional machine controls.

---

## Architecture

```mermaid
flowchart LR
    subgraph Sim ["Gazebo Harmonic + ROS 2 Jazzy (WSL2 / Ubuntu 24.04)"]
        GZ["Injection Molding Machine<br/>injection_moulding_description"]
        NODE["Twin Driver & HUD Node<br/>gazebo_twin_node.py"]
        BR["ROS 2 → FastAPI Bridge<br/>ros2_bridge.py (4 Hz)"]
    end

    subgraph API ["FastAPI Backend (port 8000)"]
        DATA["POST /data · GET /data<br/>Sensor Fusion"]
        CTRL["GET /control · POST /control<br/>Live Machine Control"]
        ML["ML Engine (ml/predict.py)<br/>IsolationForest + LinearRegression"]
        WS["WebSocket /ws"]
    end

    subgraph UI ["React Dashboard (port 5173)"]
        DASH["3-Tier Telemetry Dashboard<br/>Live Charts, Specs & Alerts"]
        PANEL["Interactive Control Panel<br/>Auto/Manual, Mold, Screw, E-Stop"]
        CAM["Live 960×540 Camera Stream<br/>MJPEG :8080/stream"]
    end

    GZ <-->|"/joint_states & controllers"| NODE
    GZ -->|"/camera/image_raw"| NODE
    NODE -->|"5 telemetry topics"| BR
    BR -->|"HTTP keep-alive"| DATA
    DATA <--> ML
    DATA --> WS
    WS --> DASH
    PANEL -->|"POST /control"| CTRL
    CTRL -->|"100 ms poll"| NODE
    NODE -->|"MJPEG + HUD"| CAM
```

---

## Repository Structure

```text
injection-moulding-digital-twin/
├── smart-energy-system/             # FastAPI backend, ML engine, bridges, sensors & React UI
│   ├── backend/                     # FastAPI app, Pydantic schemas, fusion & ML integration
│   ├── ml/                          # IsolationForest anomaly detection & LinearRegression optimizer
│   ├── simulation/                  # Gazebo twin driver, ROS 2 bridge, mock controller, launcher
│   ├── sensors/                     # Hardware/simulated edge sensors (IR, DS18B20, OpenCV camera)
│   ├── frontend/                    # React + Vite 3-tier dashboard & interactive control panel
│   └── README.md                    # Detailed backend/API/sensor documentation
├── injection_moulding_description/  # ROS 2 Jazzy + Gazebo Harmonic URDF/xacro & STL meshes
│   ├── config/ros2_controllers.yaml # joint_state_broadcaster, position & velocity controllers
│   ├── launch/                      # display.launch.py (RViz2) & gazebo.launch.py (Gazebo Sim)
│   ├── meshes/                      # Visual & collision STLs for base_link, slider & pusher
│   └── urdf/                        # Collision-free 0–54 mm slider limits & 960×540 camera
├── Injection Molding Machine.SLDASM # Original SolidWorks assembly source model
├── start.bat                        # One-click Windows launcher (Backend + Gazebo + Dashboard)
├── stop.bat                         # Cleanly stops all Windows & WSL2 Digital Twin processes
└── .gitignore
```

---

## Quick Start (Windows + WSL2 Ubuntu 24.04)

### Prerequisites
- **Windows:** Python 3.10+ (`pip install -r smart-energy-system/backend/requirements.txt`) and Node.js 18+ (`cd smart-energy-system/frontend && npm install`)
- **WSL2 (`Ubuntu-24.04`):** ROS 2 Jazzy, Gazebo Harmonic (`ros_gz_sim`, `ros_gz_bridge`, `gz_ros2_control`), `python3-requests`, `python3-opencv`

### 1. Build the ROS 2 package inside WSL2 (once)
```bash
ln -sfn "/mnt/e/gna hackthon 2026/injection_moulding_description" ~/ros2_ws/src/injection_moulding_description
cd ~/ros2_ws && colcon build --packages-select injection_moulding_description --symlink-install
```

### 2. Launch everything with one click
Double-click **`start.bat`** — it starts the FastAPI backend (`0.0.0.0:8000`), Gazebo Harmonic (`960×540` headless + `FASTDDS_BUILTIN_TRANSPORTS=UDPv4`), the React dashboard (`127.0.0.1:5173`), and opens your browser automatically.

- **Dashboard:** http://127.0.0.1:5173/
- **API Docs (Swagger UI):** http://127.0.0.1:8000/docs
- **Direct Camera Stream:** http://localhost:8080/stream?topic=/camera/image_raw

Double-click **`stop.bat`** to shut down all services cleanly.

> **No ROS 2 / Gazebo?** Run the standalone Python mock simulator instead: see [smart-energy-system/README.md](smart-energy-system/README.md).

---

## Key Highlights
- **Collision-Free Mold Kinematics:** Corrected Fusion 360 slider limits from `-45..+19 mm` (wall clipping) to exact CAD clearance `0.0..54.0 mm`.
- **Real-Time Low-Latency Control (~240–360 ms):** Eliminated 5-second WSL2 `rclpy.create_timer` stalls via threaded Python loops + `FASTDDS_BUILTIN_TRANSPORTS=UDPv4`, persistent HTTP keep-alive sessions, and optimistic/throttled UI sliders.
- **Crisp HD Live Feed:** `960×540` Gazebo camera with off-thread JPEG encoding and a live HUD (`AUTO` / `MANUAL` / `E-STOP`, cycle phase, slider mm, screw rad/s).
- **Clean Repository:** Removed previously committed `node_modules/`, `__pycache__/`, and `node.msi` installer.
