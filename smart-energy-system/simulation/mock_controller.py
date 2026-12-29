import time
import random
import requests
from datetime import datetime

# Backend API Endpoint
API_URL = "http://localhost:8000/data"

def generate_mock_data():
    """Generates realistic industrial MachineData based on operational cycles."""
    # Define phase distribution (Machine is usually Injection, sometimes Cooling, rarely Idle)
    cycle_types = ["Injection", "Cooling", "Idle"]
    weights = [0.5, 0.4, 0.1]
    current_cycle = random.choices(cycle_types, weights=weights)[0]
    
    # State-based parameters
    if current_cycle == "Injection":
        # High heat and high pressure
        base_temp = random.uniform(180.0, 225.0)  # Chance to trigger >200 anomaly
        base_force = random.uniform(700.0, 850.0) # Chance to trigger >800 anomaly
        power_range = (10.0, 25.0)
    elif current_cycle == "Cooling":
        # Dropping heat, holding moderate pressure
        base_temp = random.uniform(100.0, 160.0)
        base_force = random.uniform(300.0, 500.0)
        power_range = (5.0, 12.0)
    else: 
        # Idle state
        base_temp = random.uniform(60.0, 90.0)
        base_force = 0.0
        power_range = (0.5, 2.0)

    # Simulate sub-processes
    num_processes = random.randint(2, 4)
    processes = []
    total_power = 0.0
    
    for i in range(num_processes):
        power = random.uniform(*power_range)
        processes.append({
            "process_id": i + 1,
            "power": round(power, 2)
        })
        total_power += power

    # Create remaining parameters with random variance
    cooling_temp = random.uniform(15.0, 25.0) 
    time_taken = random.uniform(1.5, 8.0)

    # Build Pydantic-compliant dictionary payload
    payload = {
        "processes": processes,
        "total_power": round(total_power, 2),
        "temperature": round(base_temp, 2),
        "cooling_temp": round(cooling_temp, 2),
        "cycle_type": current_cycle,
        "clamping_force": round(base_force, 2),
        "time_taken": round(time_taken, 2),
        "timestamp": datetime.now().isoformat()
    }
    
    return payload


def run_simulation():
    """Main loop to continuously generate and push data to the backend."""
    print("=========================================")
    print(" Industrial Digital Twin - Sim Controller  ")
    print("=========================================")
    print(f"Targeting Backend: {API_URL}")
    print("Press Ctrl+C to stop.\n")
    
    while True:
        try:
            # 1. Generate data
            payload = generate_mock_data()
            
            # 2. Push to REST API
            response = requests.post(API_URL, json=payload, timeout=2.0)
            
            # 3. Log Output
            timestamp = datetime.now().strftime('%H:%M:%S')
            if response.status_code == 200:
                print(f"[{timestamp}] SUCCESS -> Phase: {payload['cycle_type']:<9} | Power: {payload['total_power']:>5}kW | Temp: {payload['temperature']}°C")
            else:
                print(f"[{timestamp}] ERROR -> Server returned status code {response.status_code}")
                
        except requests.exceptions.ConnectionError:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Connection Refused: Make sure the FastAPI backend is running!")
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Unexpected Error: {e}")
            
        # Wait exactly one second before simulating the next snapshot
        time.sleep(1)

if __name__ == "__main__":
    run_simulation()
