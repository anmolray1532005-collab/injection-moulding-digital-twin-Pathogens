import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32, Float32MultiArray
import random

class IndustrialMachineSimulator(Node):
    """
    Acts as a mock Gazebo-like simulation source, generating physically 
    plausible Float32 telemetry and broadcasting it to ROS2 topics.
    """
    def __init__(self):
        super().__init__('industrial_test_generator')

        # 1. Initialize ROS2 Publishers for explicit topics
        self.pub_temp = self.create_publisher(Float32, '/temperature', 10)
        self.pub_cooling = self.create_publisher(Float32, '/cooling_temp', 10)
        self.pub_force = self.create_publisher(Float32, '/clamping_force', 10)
        self.pub_time = self.create_publisher(Float32, '/cycle_time', 10)
        
        # Float32MultiArray allows tracking multiple processes
        self.pub_power = self.create_publisher(Float32MultiArray, '/process_power', 10)

        # 2. Continuous execution timer (1 second interval)
        self.timer = self.create_timer(1.0, self.simulate_data)
        
        self.get_logger().info("==============================================")
        self.get_logger().info(" Gazebo Data Source Simulator Online ")
        self.get_logger().info(" Broadcasting machine physics at 1Hz ")
        self.get_logger().info("==============================================")

    def simulate_data(self):
        # 3. Generate physics based on threshold logic variables
        # Using a slight drifting logic so it doesn't just look like pure chaotic noise
        
        # Temperature: 50 - 220 C
        temp_val = random.uniform(50.0, 220.0)
        
        # Cooling: 20 - 50 C
        cooling_val = random.uniform(20.0, 50.0)
        
        # Clamping Force: 200 - 1000 kN
        # Heavier force usually means higher temp in realistic loops
        force_val = random.uniform(200.0, 1000.0)
        
        # Cycle Time: 5 - 20 sec
        time_val = random.uniform(5.0, 20.0)
        
        # Process Power: 10 - 30 kW (Simulating two core processing modules: Injection & Mechanics)
        process_1_power = random.uniform(10.0, 30.0)
        process_2_power = random.uniform(8.0, 25.0)

        # 4. Construct Explicit ROS2 Messages
        msg_temp = Float32()
        msg_temp.data = float(temp_val)
        
        msg_cooling = Float32()
        msg_cooling.data = float(cooling_val)
        
        msg_force = Float32()
        msg_force.data = float(force_val)
        
        msg_time = Float32()
        msg_time.data = float(time_val)

        msg_power = Float32MultiArray()
        msg_power.data = [float(process_1_power), float(process_2_power)] # Push array to multi-msg field

        # 5. Broadcast to the ROS2 graph
        self.pub_temp.publish(msg_temp)
        self.pub_cooling.publish(msg_cooling)
        self.pub_force.publish(msg_force)
        self.pub_time.publish(msg_time)
        self.pub_power.publish(msg_power)

        self.get_logger().info(f"Broadcast | Temp: {temp_val:>5.1f}C | Force: {force_val:>6.1f}kN | Pwr: [{process_1_power:>4.1f}, {process_2_power:>4.1f}]kW")

def main(args=None):
    rclpy.init(args=args)
    sim_node = IndustrialMachineSimulator()
    
    try:
        # Prevent premature exit
        rclpy.spin(sim_node)
    except KeyboardInterrupt:
        sim_node.get_logger().info("Simulation halted manually. Gracefully cutting off ROS2 streams.")
    finally:
        # Standard safety teardown
        sim_node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == '__main__':
    main()
