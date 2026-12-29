#!/usr/bin/env bash
# Launches the Injection Molding Machine in Gazebo Harmonic (ROS 2 Jazzy),
# starts the physics-linked cycle/telemetry node, and bridges data to FastAPI.
#
# Usage (inside WSL2 Ubuntu-24.04):
#   bash "/mnt/e/gna hackthon 2026/smart-energy-system/simulation/start_gazebo_twin.sh"
#
# Optional env vars:
#   BACKEND_URL=http://<WINDOWS_IP>:8000/data  (auto-detected via default gateway if unset)
#   GUI=1                                      (set to 1 to also open the desktop Gazebo window)

set -e

source /opt/ros/jazzy/setup.bash
if [ -f "$HOME/ros2_ws/install/setup.bash" ]; then
  source "$HOME/ros2_ws/install/setup.bash"
fi

# Prevent ROS 2 Jazzy Fast-DDS SHM 5-second stalls on WSL2
export FASTDDS_BUILTIN_TRANSPORTS="${FASTDDS_BUILTIN_TRANSPORTS:-UDPv4}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WIN_HOST_IP="$(ip route show default | awk '{print $3}')"
export BACKEND_URL="${BACKEND_URL:-http://${WIN_HOST_IP}:8000/data}"
if [ "${GUI:-0}" = "1" ]; then
  GZ_ARGS="${GZ_ARGS:--r empty.sdf}"
else
  # Default to fast headless-rendering server so the dashboard video + controls stay responsive
  GZ_ARGS="${GZ_ARGS:--r -s --headless-rendering empty.sdf}"
fi

echo "========================================================"
echo " Starting Gazebo Harmonic Digital Twin"
echo " Backend URL : $BACKEND_URL"
echo " MJPEG Video : http://localhost:8080/stream?topic=/camera/image_raw"
echo "========================================================"

cleanup() {
  echo "Stopping Gazebo Digital Twin processes..."
  kill 0 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Clean up any stale Gazebo / ROS2 instances before launching fresh
pkill -9 -f "gazebo.launch.py" 2>/dev/null || true
pkill -9 -f "gazebo_twin_node.py" 2>/dev/null || true
pkill -9 -f "ros2_bridge.py" 2>/dev/null || true
pkill -9 -f "robot_state_publisher" 2>/dev/null || true
pkill -9 -f "parameter_bridge" 2>/dev/null || true
pkill -9 -f "gz sim" 2>/dev/null || true
sleep 1

ros2 launch injection_moulding_description gazebo.launch.py "gz_args:=${GZ_ARGS}" &
sleep 6

python3 "$SCRIPT_DIR/gazebo_twin_node.py" &
sleep 2

python3 "$SCRIPT_DIR/ros2_bridge.py"
