import os
from datetime import datetime
import threading
import time

import rclpy
from rclpy.node import Node
import requests
from std_msgs.msg import Float32, Float32MultiArray, String


class GazeboFastAPIBridge(Node):
    """
    Low-latency ROS2 -> FastAPI bridge using a persistent HTTP keep-alive Session.
    Posts at 4 Hz (0.25 s) so dashboard updates respond immediately to Gazebo controls.
    """

    def __init__(self):
        super().__init__("gazebo_fastapi_bridge")

        self.backend_url = os.environ.get("BACKEND_URL", "http://localhost:8000/data")
        self.session = requests.Session()
        self.last_log_time = 0.0

        self.latest_temp = 25.0
        self.latest_cooling = 20.0
        self.latest_force = 0.0
        self.latest_time = 0.0
        self.latest_power_array = []
        self.latest_cycle_type = None

        self.create_subscription(Float32, "/temperature", self.temp_cb, 10)
        self.create_subscription(Float32, "/cooling_temp", self.cooling_cb, 10)
        self.create_subscription(Float32, "/clamping_force", self.force_cb, 10)
        self.create_subscription(Float32, "/cycle_time", self.time_cb, 10)
        self.create_subscription(Float32MultiArray, "/process_power", self.power_cb, 10)
        self.create_subscription(String, "/cycle_type", self.cycle_cb, 10)

        self._stop_event = threading.Event()
        self._push_thread = threading.Thread(target=self._push_loop, daemon=True)
        self._push_thread.start()
        self.get_logger().info(f"ROS2 -> FastAPI Bridge started (4 Hz threaded keep-alive) | Target: {self.backend_url}")

    def _push_loop(self):
        while not self._stop_event.is_set():
            self.push_to_backend()
            time.sleep(0.25)

    def temp_cb(self, msg):
        self.latest_temp = getattr(msg, "data", 25.0)

    def cooling_cb(self, msg):
        self.latest_cooling = getattr(msg, "data", 20.0)

    def force_cb(self, msg):
        self.latest_force = getattr(msg, "data", 0.0)

    def time_cb(self, msg):
        self.latest_time = getattr(msg, "data", 0.0)

    def power_cb(self, msg):
        if hasattr(msg, "data"):
            self.latest_power_array = list(msg.data)

    def cycle_cb(self, msg):
        if hasattr(msg, "data") and msg.data:
            self.latest_cycle_type = str(msg.data)

    def deduce_cycle_type(self, total_power):
        if self.latest_cycle_type:
            return self.latest_cycle_type
        if total_power > 25:
            return "Injection"
        elif total_power > 8:
            return "Cooling"
        return "Idle"

    def push_to_backend(self):
        if self.latest_power_array:
            processes = [
                {"process_id": idx + 1, "power": float(p_val)}
                for idx, p_val in enumerate(self.latest_power_array)
            ]
        else:
            processes = [{"process_id": 1, "power": 0.0}]

        total_power = sum(p["power"] for p in processes)

        payload = {
            "source": "simulation",
            "processes": processes,
            "total_power": round(total_power, 2),
            "temperature": float(self.latest_temp),
            "cooling_temp": float(self.latest_cooling),
            "cycle_type": self.deduce_cycle_type(total_power),
            "clamping_force": float(self.latest_force),
            "time_taken": float(self.latest_time),
            "timestamp": datetime.now().isoformat(),
        }

        try:
            req = self.session.post(self.backend_url, json=payload, timeout=0.4)
            now = time.monotonic()
            if req.status_code == 200 and now - self.last_log_time >= 2.0:
                self.last_log_time = now
                self.get_logger().info(
                    f"Stream OK | {payload['cycle_type']:<9} | Temp: {self.latest_temp:.1f}C | "
                    f"Force: {self.latest_force:.1f}kN | Pwr: {total_power:.1f}kW"
                )
            elif req.status_code != 200:
                self.get_logger().warn(f"Backend HTTP error: {req.status_code}")
        except requests.exceptions.ConnectionError:
            self.get_logger().error(f"Connection refused at {self.backend_url}. Is the FastAPI backend running?")
        except Exception as e:
            self.get_logger().error(f"Failed to post to FastAPI: {e}")


def main(args=None):
    rclpy.init(args=args)
    node = GazeboFastAPIBridge()
    try:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.05)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down bridge...")
    finally:
        node._stop_event.set()
        node.session.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
