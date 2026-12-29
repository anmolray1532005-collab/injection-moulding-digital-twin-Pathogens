#!/usr/bin/env python3
"""
Low-latency Gazebo Harmonic Digital Twin Driver, Telemetry Node & Control Receiver.

Optimizations for real-time control:
- Uses a persistent HTTP keep-alive Session for polling /control (every 100 ms).
- Never blocks the ROS2 control/telemetry loop on OpenCV JPEG encoding: image_cb
  only stores the latest raw frame reference, and a background thread encodes
  and streams MJPEG only when a new frame arrives (zero duplicate HTTP spam).
- Runs control commands at 20 Hz and telemetry updates at 4 Hz.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import threading
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
import requests
from sensor_msgs.msg import Image, JointState
from std_msgs.msg import Float32, Float32MultiArray, Float64MultiArray, String

try:
    import cv2
    import numpy as np
    HAS_CV = True
except ImportError:
    HAS_CV = False


class _FrameStore:
    """Thread-safe store with frame sequence number so MJPEG only sends new frames."""

    def __init__(self):
        self._cond = threading.Condition()
        self._raw = None
        self._raw_seq = 0
        self._jpeg = None
        self._jpeg_seq = 0

    def set_raw(self, data: bytes, width: int, height: int, encoding: str):
        with self._cond:
            self._raw = (data, width, height, encoding)
            self._raw_seq += 1
            self._cond.notify_all()

    def wait_next_raw(self, last_seq: int, timeout: float = 0.5):
        with self._cond:
            if self._raw_seq == last_seq:
                self._cond.wait(timeout=timeout)
            return self._raw, self._raw_seq

    def set_jpeg(self, jpeg_bytes: bytes):
        with self._cond:
            self._jpeg = jpeg_bytes
            self._jpeg_seq += 1
            self._cond.notify_all()

    def wait_next_jpeg(self, last_seq: int, timeout: float = 1.0):
        with self._cond:
            if self._jpeg_seq == last_seq:
                self._cond.wait(timeout=timeout)
            return self._jpeg, self._jpeg_seq

    def has_jpeg(self) -> bool:
        with self._cond:
            return self._jpeg is not None


def _start_mjpeg_server(frame_store: _FrameStore, port: int = 8080):
    class MJPEGHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def do_GET(self):
            if self.path.startswith("/stream"):
                self.send_response(200)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-cache, private")
                self.send_header("Pragma", "no-cache")
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                last_seq = 0
                try:
                    while True:
                        jpeg, seq = frame_store.wait_next_jpeg(last_seq, timeout=1.0)
                        if jpeg is not None and seq != last_seq:
                            last_seq = seq
                            self.wfile.write(b"--frame\r\n")
                            self.wfile.write(b"Content-Type: image/jpeg\r\n")
                            self.wfile.write(f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii"))
                            self.wfile.write(jpeg)
                            self.wfile.write(b"\r\n")
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return
            elif self.path == "/health":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"frame_ready" if frame_store.has_jpeg() else b"waiting_for_camera")
            else:
                self.send_response(404)
                self.end_headers()

    server = ThreadingHTTPServer(("0.0.0.0", port), MJPEGHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def _derive_control_url() -> str:
    explicit = os.environ.get("CONTROL_URL")
    if explicit:
        return explicit
    backend_url = os.environ.get("BACKEND_URL", "")
    if backend_url.endswith("/data"):
        return backend_url[:-5] + "/control"
    return "http://localhost:8000/control"


class GazeboTwinNode(Node):
    SLIDER_JOINT = "base_link_to_slider_joint"
    PUSHER_JOINT = "base_link_to_pusher_joint"

    SLIDER_OPEN = 0.0
    SLIDER_CLOSED = 0.054
    CYCLE_DURATION = 16.0  # 0-2: Idle, 2-5: Clamp, 5-10: Injection, 10-14: Cooling, 14-16: Open

    def __init__(self):
        super().__init__("gazebo_twin_node")

        self.cycle_phase_time = 0.0
        self.last_control_tick = time.monotonic()
        self.last_log_time = 0.0

        self.enable_mjpeg = os.environ.get("ENABLE_MJPEG", "1") != "0"
        self.mjpeg_port = int(os.environ.get("MJPEG_PORT", "8080"))
        self.control_url = _derive_control_url()

        # Live control state synced from FastAPI /control
        self._ctrl_lock = threading.Lock()
        self.auto_cycle = os.environ.get("AUTO_CYCLE", "1") != "0"
        self.cycle_speed = 1.0
        self.manual_slider_target = self.SLIDER_OPEN
        self.manual_pusher_vel = 0.0
        self.emergency_stop = False

        # Latest measured joint states from Gazebo
        self.slider_pos = self.SLIDER_OPEN
        self.slider_vel = 0.0
        self.slider_eff = 0.0
        self.pusher_vel = 0.0
        self.pusher_eff = 0.0
        self.joint_states_seen = False

        # Thermal model state
        self.core_temp = 130.0
        self.cooling_temp = 20.0
        self.cycle_type = "Idle"

        # ROS2 Publishers -> Gazebo controllers
        self.pub_pos_cmd = self.create_publisher(Float64MultiArray, "/position_controller/commands", 10)
        self.pub_vel_cmd = self.create_publisher(Float64MultiArray, "/velocity_controller/commands", 10)

        # ROS2 Publishers -> Smart Energy Bridge
        self.pub_temp = self.create_publisher(Float32, "/temperature", 10)
        self.pub_cooling = self.create_publisher(Float32, "/cooling_temp", 10)
        self.pub_force = self.create_publisher(Float32, "/clamping_force", 10)
        self.pub_time = self.create_publisher(Float32, "/cycle_time", 10)
        self.pub_power = self.create_publisher(Float32MultiArray, "/process_power", 10)
        self.pub_cycle = self.create_publisher(String, "/cycle_type", 10)

        # ROS2 Subscribers <- Gazebo (use best-effort sensor QoS to prevent backpressure)
        self.create_subscription(JointState, "/joint_states", self._joint_state_cb, qos_profile_sensor_data)

        self._stop_event = threading.Event()
        self._poll_thread = threading.Thread(target=self._poll_control_loop, daemon=True)
        self._poll_thread.start()

        # Non-blocking MJPEG pipeline
        self.frame_store = _FrameStore()
        self.mjpeg_server = None
        if self.enable_mjpeg and HAS_CV:
            self.create_subscription(Image, "/camera/image_raw", self._image_cb, qos_profile_sensor_data)
            self._encode_thread = threading.Thread(target=self._encode_loop, daemon=True)
            self._encode_thread.start()
            try:
                self.mjpeg_server = _start_mjpeg_server(self.frame_store, self.mjpeg_port)
                self.get_logger().info(
                    f"MJPEG stream ready at http://localhost:{self.mjpeg_port}/stream?topic=/camera/image_raw"
                )
            except OSError as exc:
                self.get_logger().warn(f"Could not start MJPEG server on port {self.mjpeg_port}: {exc}")

        # Background threads instead of rclpy.create_timer (avoids WSL2 wait_set 5s stalls)
        self._control_thread = threading.Thread(target=self._control_loop, daemon=True)
        self._telemetry_thread = threading.Thread(target=self._telemetry_loop, daemon=True)
        self._control_thread.start()
        self._telemetry_thread.start()

        self.get_logger().info(f"Gazebo Twin Node online (real-time thread mode) | Control API: {self.control_url}")

    def _control_loop(self):
        while not self._stop_event.is_set():
            self._control_step()
            time.sleep(0.05)

    def _telemetry_loop(self):
        while not self._stop_event.is_set():
            self._publish_telemetry()
            time.sleep(0.25)

    def _poll_control_loop(self):
        session = requests.Session()
        while not self._stop_event.is_set():
            try:
                resp = session.get(self.control_url, timeout=0.35)
                if resp.status_code == 200:
                    cfg = resp.json()
                    with self._ctrl_lock:
                        self.emergency_stop = bool(cfg.get("emergency_stop", False))
                        self.auto_cycle = bool(cfg.get("auto_cycle", True)) and not self.emergency_stop
                        self.cycle_speed = max(0.25, min(3.0, float(cfg.get("cycle_speed", 1.0))))
                        self.manual_slider_target = max(
                            self.SLIDER_OPEN, min(self.SLIDER_CLOSED, float(cfg.get("slider_target", self.SLIDER_OPEN)))
                        )
                        self.manual_pusher_vel = max(0.0, min(10.0, float(cfg.get("pusher_velocity", 0.0))))
            except Exception:
                pass
            time.sleep(0.1)

    def _joint_state_cb(self, msg: JointState):
        self.joint_states_seen = True
        for idx, name in enumerate(msg.name):
            pos = msg.position[idx] if idx < len(msg.position) else 0.0
            vel = msg.velocity[idx] if idx < len(msg.velocity) else 0.0
            eff = msg.effort[idx] if idx < len(msg.effort) else 0.0
            if name == self.SLIDER_JOINT:
                self.slider_pos = float(pos)
                self.slider_vel = float(vel)
                self.slider_eff = float(eff)
            elif name == self.PUSHER_JOINT:
                self.pusher_vel = float(vel)
                self.pusher_eff = float(eff)

    def _image_cb(self, msg: Image):
        # Ultra-fast: copy raw frame bytes only; encoding happens in _encode_loop thread.
        self.frame_store.set_raw(bytes(msg.data), msg.width, msg.height, msg.encoding)

    def _encode_loop(self):
        last_seq = 0
        while not self._stop_event.is_set():
            raw, seq = self.frame_store.wait_next_raw(last_seq, timeout=0.5)
            if raw is None or seq == last_seq:
                continue
            last_seq = seq
            data, width, height, encoding = raw
            try:
                if encoding in ("rgb8", "R8G8B8"):
                    arr = np.frombuffer(data, dtype=np.uint8).reshape((height, width, 3))
                    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
                elif encoding in ("bgr8", "B8G8R8"):
                    bgr = np.frombuffer(data, dtype=np.uint8).reshape((height, width, 3)).copy()
                else:
                    continue

                with self._ctrl_lock:
                    mode_label = "E-STOP" if self.emergency_stop else ("AUTO" if self.auto_cycle else "MANUAL")
                    mode_color = (60, 60, 220) if self.emergency_stop else ((40, 175, 70) if self.auto_cycle else (30, 145, 230))

                # Compact translucent-style top-left HUD scaled cleanly for 960x540
                overlay = bgr.copy()
                cv2.rectangle(overlay, (12, 12), (425, 72), (15, 23, 42), -1)
                cv2.addWeighted(overlay, 0.78, bgr, 0.22, 0, bgr)
                cv2.putText(
                    bgr,
                    f"GZ LIVE  [{mode_label}]  {self.cycle_type.upper()}",
                    (24, 36),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.58,
                    mode_color,
                    2,
                    cv2.LINE_AA,
                )
                cv2.putText(
                    bgr,
                    f"Slider: {self.slider_pos * 1000:.1f} mm / 54 mm | Screw: {self.pusher_vel:.1f} rad/s",
                    (24, 60),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.48,
                    (226, 232, 240),
                    1,
                    cv2.LINE_AA,
                )

                ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
                if ok:
                    self.frame_store.set_jpeg(buf.tobytes())
            except Exception as exc:
                self.get_logger().debug(f"Frame encode skipped: {exc}")

    def _control_step(self):
        now = time.monotonic()
        dt = max(0.0, min(0.5, now - self.last_control_tick))
        self.last_control_tick = now

        with self._ctrl_lock:
            estop = self.emergency_stop
            auto = self.auto_cycle
            speed = self.cycle_speed
            manual_slider = self.manual_slider_target
            manual_pusher = self.manual_pusher_vel

        if estop:
            self.cycle_type = "Idle"
            target_slider = self.SLIDER_OPEN
            target_pusher_vel = 0.0
        elif auto:
            self.cycle_phase_time = (self.cycle_phase_time + dt * speed) % self.CYCLE_DURATION
            t = self.cycle_phase_time
            if t < 2.0:
                self.cycle_type = "Idle"
                target_slider = self.SLIDER_OPEN
                target_pusher_vel = 0.0
            elif t < 5.0:
                self.cycle_type = "Injection"
                alpha = (t - 2.0) / 3.0
                target_slider = self.SLIDER_OPEN + alpha * (self.SLIDER_CLOSED - self.SLIDER_OPEN)
                target_pusher_vel = 1.5
            elif t < 10.0:
                self.cycle_type = "Injection"
                target_slider = self.SLIDER_CLOSED
                target_pusher_vel = 6.0
            elif t < 14.0:
                self.cycle_type = "Cooling"
                target_slider = self.SLIDER_CLOSED
                target_pusher_vel = 0.2
            else:
                self.cycle_type = "Idle"
                alpha = (t - 14.0) / 2.0
                target_slider = self.SLIDER_CLOSED - alpha * (self.SLIDER_CLOSED - self.SLIDER_OPEN)
                target_pusher_vel = 0.0
        else:
            target_slider = manual_slider
            target_pusher_vel = manual_pusher
            closure_cmd = (target_slider - self.SLIDER_OPEN) / (self.SLIDER_CLOSED - self.SLIDER_OPEN)
            if target_pusher_vel > 1.0:
                self.cycle_type = "Injection"
            elif closure_cmd > 0.7:
                self.cycle_type = "Cooling"
            else:
                self.cycle_type = "Idle"

        self.pub_pos_cmd.publish(Float64MultiArray(data=[float(target_slider)]))
        self.pub_vel_cmd.publish(Float64MultiArray(data=[float(target_pusher_vel)]))

    def _publish_telemetry(self):
        closure = (self.slider_pos - self.SLIDER_OPEN) / (self.SLIDER_CLOSED - self.SLIDER_OPEN)
        closure = max(0.0, min(1.0, closure))

        clamping_force = max(0.0, min(950.0, closure * 760.0 + abs(self.slider_eff) * 1.5))

        screw_speed = abs(self.pusher_vel)
        slider_speed = abs(self.slider_vel)

        heater_kw = 18.5 if self.cycle_type == "Injection" else (8.0 if self.cycle_type == "Cooling" else 2.2)
        clamp_motor_kw = 1.0 + closure * 6.5 + slider_speed * 40.0 + abs(self.slider_eff) * 0.05
        screw_motor_kw = 0.4 + screw_speed * 2.2 + abs(self.pusher_eff) * 0.1

        if self.cycle_type == "Injection":
            target_temp = 205.0 if screw_speed > 4.0 else 188.0
            target_cool = 24.5
        elif self.cycle_type == "Cooling":
            target_temp = 132.0
            target_cool = 22.0
        else:
            target_temp = 82.0
            target_cool = 18.5

        self.core_temp += 0.12 * (target_temp - self.core_temp)
        self.cooling_temp += 0.14 * (target_cool - self.cooling_temp)

        self.pub_temp.publish(Float32(data=float(round(self.core_temp, 2))))
        self.pub_cooling.publish(Float32(data=float(round(self.cooling_temp, 2))))
        self.pub_force.publish(Float32(data=float(round(clamping_force, 2))))
        self.pub_time.publish(Float32(data=float(round(self.cycle_phase_time, 2))))
        self.pub_power.publish(
            Float32MultiArray(
                data=[
                    float(round(heater_kw, 2)),
                    float(round(clamp_motor_kw, 2)),
                    float(round(screw_motor_kw, 2)),
                ]
            )
        )
        self.pub_cycle.publish(String(data=self.cycle_type))

        now = time.monotonic()
        if now - self.last_log_time >= 2.0:
            self.last_log_time = now
            with self._ctrl_lock:
                mode = "E-STOP" if self.emergency_stop else ("AUTO" if self.auto_cycle else "MANUAL")
            self.get_logger().info(
                f"GZ({'OK' if self.joint_states_seen else 'WAIT'}|{mode}) | {self.cycle_type:<9} | "
                f"slider={self.slider_pos:+.4f}m | pusher={self.pusher_vel:+.2f}rad/s | "
                f"T={self.core_temp:.1f}C | F={clamping_force:.0f}kN"
            )


def main(args=None):
    rclpy.init(args=args)
    node = GazeboTwinNode()
    try:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.05)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down Gazebo Digital Twin node...")
    finally:
        node._stop_event.set()
        if node.mjpeg_server:
            node.mjpeg_server.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
