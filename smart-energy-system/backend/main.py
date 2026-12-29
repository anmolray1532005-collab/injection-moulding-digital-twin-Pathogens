import json
from datetime import datetime
from typing import List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware

try:
    from .models import MachineData, ProcessedMachineData
    from .integration import process_machine_data
except ImportError:
    from models import MachineData, ProcessedMachineData
    from integration import process_machine_data

# Live sensor tracking structures for Data Fusion
gazebo_raw: dict = {}
esp32_raw: dict = {}
ds18b20_raw: dict = {}
esp32_last_timestamp: Optional[datetime] = None
ds18b20_last_timestamp: Optional[datetime] = None

camera_state: dict = {"status": None, "last_updated": None}
control_state: dict = {
    "auto_cycle": True,
    "cycle_speed": 1.0,
    "slider_target": 0.0,
    "pusher_velocity": 0.0,
    "emergency_stop": False,
    "updated_at": None,
}
latest_data: Optional[ProcessedMachineData] = None

SENSOR_TIMEOUT_SECONDS = 5.0


class ConnectionManager:
    """Manages active WebSocket dashboard subscribers."""

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception:
                self.disconnect(connection)


manager = ConnectionManager()

app = FastAPI(
    title="Smart Energy Digital Twin API",
    description="Real-time telemetry ingestion, sensor fusion, ML optimization, and WebSocket streaming.",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _is_recent(ts: Optional[datetime], timeout: float = SENSOR_TIMEOUT_SECONDS) -> bool:
    return bool(ts and (datetime.now() - ts).total_seconds() < timeout)


@app.get("/health")
async def health_check():
    """Service health and active sensor/client status."""
    return {
        "status": "ok",
        "connected_clients": len(manager.active_connections),
        "sensors": {
            "simulation_active": bool(gazebo_raw),
            "esp32_active": _is_recent(esp32_last_timestamp),
            "ds18b20_active": _is_recent(ds18b20_last_timestamp),
            "camera_active": _is_recent(camera_state["last_updated"]),
        },
        "has_data": latest_data is not None,
        "control": control_state,
    }


@app.get("/control")
async def get_control_state():
    """Returns the latest Gazebo Digital Twin control commands."""
    return control_state


@app.post("/control")
async def update_control_state(payload: dict):
    """Updates Gazebo Digital Twin control commands from the React dashboard."""
    if "emergency_stop" in payload:
        estop = bool(payload["emergency_stop"])
        control_state["emergency_stop"] = estop
        if estop:
            control_state["auto_cycle"] = False
            control_state["slider_target"] = 0.0
            control_state["pusher_velocity"] = 0.0

    if "auto_cycle" in payload and not control_state["emergency_stop"]:
        control_state["auto_cycle"] = bool(payload["auto_cycle"])

    if "cycle_speed" in payload:
        control_state["cycle_speed"] = max(0.25, min(3.0, float(payload["cycle_speed"])))

    if "slider_target" in payload:
        control_state["slider_target"] = max(0.0, min(0.054, float(payload["slider_target"])))

    if "pusher_velocity" in payload:
        control_state["pusher_velocity"] = max(0.0, min(10.0, float(payload["pusher_velocity"])))

    control_state["updated_at"] = datetime.now().isoformat()
    return {"status": "success", "control": control_state}


@app.post("/camera-status")
async def receive_camera_status(payload: dict):
    """Receives motion-detection status updates from sensors/camera_monitor.py."""
    camera_state["status"] = payload.get("status", "Unknown")
    camera_state["last_updated"] = datetime.now()
    return {"status": "success", "camera_status": camera_state["status"]}


@app.post("/data")
async def receive_data(payload: dict):
    """
    Receives raw telemetry dicts, fuses simulation + hardware sensor sources
    (hardware sensors take priority over simulation while active), runs ML/threshold
    analysis, and immediately broadcasts ProcessedMachineData over WebSocket.
    """
    global gazebo_raw, esp32_raw, ds18b20_raw
    global esp32_last_timestamp, ds18b20_last_timestamp, latest_data

    packet = dict(payload)
    source = packet.pop("source", "simulation")

    if source == "esp32":
        esp32_raw = packet
        esp32_last_timestamp = datetime.now()
    elif source == "ds18b20":
        ds18b20_raw = packet
        ds18b20_last_timestamp = datetime.now()
    else:
        gazebo_raw = packet

    # Fuse sources: simulation base -> hardware sensor overlays
    merged_dict = gazebo_raw.copy()
    active_sources = ["simulation"] if gazebo_raw else []

    if _is_recent(esp32_last_timestamp):
        merged_dict.update(esp32_raw)
        active_sources.append("esp32")

    if _is_recent(ds18b20_last_timestamp):
        merged_dict.update(ds18b20_raw)
        active_sources.append("ds18b20")

    fused_source = " + ".join(active_sources) if active_sources else source
    active_camera_status = camera_state["status"] if _is_recent(camera_state["last_updated"]) else None

    try:
        if "processes" not in merged_dict or not merged_dict["processes"]:
            merged_dict["processes"] = [
                {"process_id": 1, "power": float(merged_dict.get("total_power", 0.0))}
            ]
        if "timestamp" not in merged_dict or not merged_dict["timestamp"]:
            merged_dict["timestamp"] = datetime.now().isoformat()

        machine_entry = MachineData(**merged_dict)
        latest_data = process_machine_data(
            machine_entry,
            source=fused_source,
            camera_status=active_camera_status,
        )

        data_json = json.dumps(jsonable_encoder(latest_data))
        await manager.broadcast(data_json)

    except Exception as e:
        print(f"Data Fusion Error. Dropping invalid packet: {e}")
        return {"status": "error", "message": f"Failed to fuse incoming packet: {e}"}

    return {"status": "success", "source": fused_source}


@app.get("/data")
async def get_latest_data():
    """Returns the latest ProcessedMachineData snapshot."""
    if latest_data:
        return latest_data
    return {"message": "No data available yet"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint streaming real-time ProcessedMachineData to the React dashboard."""
    await manager.connect(websocket)
    try:
        if latest_data:
            await websocket.send_text(json.dumps(jsonable_encoder(latest_data)))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
