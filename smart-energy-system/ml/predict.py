import warnings
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression

warnings.filterwarnings("ignore")


class SmartEnergyMLPredictor:
    """
    Machine learning engine for the industrial digital twin.
    - Anomaly Detection: Isolation Forest (unsupervised outlier detection)
    - Power Optimization: Linear Regression (estimates optimal power draw)
    """

    def __init__(self):
        self.anomaly_detector = IsolationForest(contamination=0.05, random_state=42)
        self.power_optimizer = LinearRegression()
        self.is_trained = False

    def _extract_features(self, data):
        """Extract [temperature, cooling_temp, clamping_force, time_taken] and total power."""
        if isinstance(data, dict):
            processes = data.get("processes", [])
            process_sum = sum(
                p.get("power", 0.0) if isinstance(p, dict) else getattr(p, "power", 0.0)
                for p in processes
            )
            raw_total = data.get("total_power", 0.0)
            total_power = process_sum if process_sum > 0 else raw_total
            temp = data.get("temperature", 0.0)
            cooling_temp = data.get("cooling_temp", 0.0)
            force = data.get("clamping_force", 0.0)
            time_taken = data.get("time_taken", 0.0)
        else:
            process_sum = sum(p.power for p in data.processes) if data.processes else 0.0
            total_power = process_sum if process_sum > 0 else data.total_power
            temp = data.temperature
            cooling_temp = data.cooling_temp
            force = data.clamping_force
            time_taken = data.time_taken

        return [temp, cooling_temp, force, time_taken], float(total_power)

    def train(self, historical_data):
        """Train both models using at least 5 historical MachineData samples."""
        if not historical_data or len(historical_data) < 5:
            return False

        X = []
        y_power = []

        for data in historical_data:
            features, total_power = self._extract_features(data)
            X.append(features)
            # Demo target: 8% reduction target relative to historical draw.
            # Replace with measured optimal energy values in production.
            y_power.append(total_power * 0.92)

        X_arr = np.array(X)
        y_arr = np.array(y_power)

        self.anomaly_detector.fit(X_arr)
        self.power_optimizer.fit(X_arr, y_arr)
        self.is_trained = True
        return True

    def predict(self, current_data):
        """Return optimized power suggestion, anomaly flag, and model training status."""
        features, total_power = self._extract_features(current_data)
        X_current = np.array([features])

        if not self.is_trained:
            # Heuristic fallback before enough live telemetry is collected to train
            optimized_power = float(total_power * 0.95)
            is_anomaly = bool(features[0] > 200 or total_power > 60)
        else:
            anomaly_pred = self.anomaly_detector.predict(X_current)[0]
            is_anomaly = bool(anomaly_pred == -1)
            optimized_power = float(self.power_optimizer.predict(X_current)[0])

        return {
            "optimized_power_suggestion": max(0.0, round(optimized_power, 2)),
            "ml_anomaly_detected": is_anomaly,
            "ml_model_trained": self.is_trained,
        }
