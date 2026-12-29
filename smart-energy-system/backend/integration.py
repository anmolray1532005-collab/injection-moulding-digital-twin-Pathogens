from collections import deque
from datetime import datetime
import os
import sys
from typing import Optional

try:
    from .models import MachineData, ProcessedMachineData
except ImportError:
    from models import MachineData, ProcessedMachineData

# Ensure the project root is importable so `ml.predict` resolves from any cwd
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from ml.predict import SmartEnergyMLPredictor
    ml_engine = SmartEnergyMLPredictor()
except ImportError:
    print("Warning: scikit-learn/numpy not installed. ML features running in basic fallback mode.")
    ml_engine = None

# Rolling history buffer used to auto-train the ML engine on live telemetry
_training_buffer = deque(maxlen=100)
MIN_SAMPLES_TO_TRAIN = 20

# Industrial operating thresholds
TEMP_CRITICAL_C = 200.0
COOLING_DELTA_MIN_C = 20.0
POWER_OVERLOAD_KW = 40.0
CLAMPING_FORCE_MAX_KN = 800.0


def process_machine_data(
    data: MachineData,
    source: str = "simulation",
    camera_status: Optional[str] = None,
) -> ProcessedMachineData:
    """
    Core processing layer: computes derived metrics, evaluates safety thresholds,
    and runs ML anomaly detection + power optimization on a fused MachineData packet.
    """
    alerts = []

    # Derived metrics
    total_power = sum(p.power for p in data.processes) if data.processes else data.total_power
    cooling_efficiency = round(data.temperature - data.cooling_temp, 2)

    # Record sample and auto-train the ML models once enough history exists
    optimized_power = None
    is_ml_anomaly = False
    ml_model_trained = False

    if ml_engine:
        try:
            _training_buffer.append(data)
            if not ml_engine.is_trained and len(_training_buffer) >= MIN_SAMPLES_TO_TRAIN:
                ml_engine.train(list(_training_buffer))
                print(f"[{datetime.now().isoformat()}] ML Engine trained on {len(_training_buffer)} live samples.")

            ml_results = ml_engine.predict(data)
            optimized_power = ml_results.get("optimized_power_suggestion")
            is_ml_anomaly = bool(ml_results.get("ml_anomaly_detected"))
            ml_model_trained = bool(ml_results.get("ml_model_trained"))
            if is_ml_anomaly:
                alerts.append("ML Engine: Complex Anomaly Profile Detected")
        except Exception as e:
            print(f"ML Engine Error: {e}")

    # Hard-threshold anomaly checks
    if data.temperature > TEMP_CRITICAL_C:
        alerts.append("Overheating detected")

    if cooling_efficiency < COOLING_DELTA_MIN_C:
        alerts.append("Cooling system inefficient")

    if total_power >= POWER_OVERLOAD_KW:
        alerts.append("Power overload detected")

    if data.clamping_force > CLAMPING_FORCE_MAX_KN:
        alerts.append("Excessive clamping force - mechanical stress risk")

    # Overall status
    if len(alerts) > 1:
        status = "Critical"
    elif len(alerts) == 1:
        status = "Warning"
    else:
        status = "Normal"

    if alerts:
        print(f"[{datetime.now().isoformat()}] ANOMALIES DETECTED: {', '.join(alerts)}")

    return ProcessedMachineData(
        processes=data.processes,
        total_power=round(total_power, 2),
        cooling_efficiency=cooling_efficiency,
        temperature=round(data.temperature, 2),
        cooling_temp=round(data.cooling_temp, 2),
        cycle_type=data.cycle_type,
        clamping_force=round(data.clamping_force, 2),
        time_taken=round(data.time_taken, 2),
        alerts=alerts,
        status=status,
        source=source,
        optimized_power_suggestion=optimized_power,
        ml_anomaly_detected=is_ml_anomaly,
        ml_model_trained=ml_model_trained,
        camera_status=camera_status,
        timestamp=data.timestamp or datetime.now(),
    )
