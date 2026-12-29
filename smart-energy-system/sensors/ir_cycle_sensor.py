import time
import requests
from datetime import datetime

# Attempt to load Raspberry Pi / ESP hardware libraries
try:
    import RPi.GPIO as GPIO
    HAS_HW = True
except ImportError:
    HAS_HW = False

IR_PIN = 14
BACKEND_GET_URL = "http://localhost:8000/data"
BACKEND_POST_URL = "http://localhost:8000/data"

class IRCycleSensor:
    """
    Monitors an IR photoelectric gate or proximity sensor.
    Detects Rising/Falling edges to calculate live cycle times and 
    machine phase modes (Injection vs Cooling vs Idle).
    """
    def __init__(self):
        self.state = "Idle"
        self.cycle_start_time = None
        self.last_state_push = time.time()
        
        # Hardware Setup
        if HAS_HW:
            GPIO.setmode(GPIO.BCM)
            # Typically IR modules pull low when obstacle detected
            GPIO.setup(IR_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            print(f"Hardware IR Sensor bound to GPIO {IR_PIN}")
        else:
            print("Hardware GPIO not found. Running IR signal physics simulator.")
            self.sim_start_time = time.time()

    def read_signal(self):
        """Reads raw boolean edge high/low from the IR pin."""
        if HAS_HW:
            # Active LOW logic: True if beam is broken / machine closed
            return GPIO.input(IR_PIN) == GPIO.LOW
            
        # Simulation Logic: 
        # Simulates a machine closing (beam broken) for 8 seconds, then opening (idle) for 2 seconds.
        loop_time = (time.time() - self.sim_start_time) % 10.0
        return loop_time < 8.0 

    def process_logic(self):
        """Evaluates edges to build logical states."""
        is_blocked = self.read_signal()
        now = time.time()
        
        # Determine Cycle Start/End and calculate Time Taken
        if self.state == "Idle" and is_blocked:
            # RISING EDGE: Machine closed the mold, cycle starts.
            self.state = "Injection"
            self.cycle_start_time = now
            print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ++ RISING EDGE: Cycle Started (Injection)")
            
        elif self.state == "Injection" and is_blocked:
            # An IR sensor just yields blocked/unblocked. We deduce transit to Cooling
            # if the mold remains closed past the standard injection time limit.
            if self.cycle_start_time and (now - self.cycle_start_time) > 4.5:
                self.state = "Cooling"
                print(f"[{datetime.now().strftime('%H:%M:%S')}]    PHASE SHIFT: Injection complete -> Cooling")
                
        elif (self.state == "Injection" or self.state == "Cooling") and not is_blocked:
            # FALLING EDGE: Mold opened, cycle finished.
            time_taken = now - self.cycle_start_time if self.cycle_start_time else 0.0
            self.state = "Idle"
            print(f"[{datetime.now().strftime('%H:%M:%S')}] -- FALLING EDGE: Cycle Ended | Total Time: {time_taken:.2f}s")
            self.cycle_start_time = None
            return time_taken
            
        # Calculates live rolling time during active cycles
        current_time_taken = now - self.cycle_start_time if self.cycle_start_time else 0.0
        return current_time_taken

    def run(self):
        print("=========================================")
        print(" IR Cycle Tracker Node                   ")
        print("=========================================")
        
        while True:
            live_time_taken = self.process_logic()
            
            # Throttle network streams to roughly 2Hz
            if time.time() - self.last_state_push >= 0.5:
                try:
                    # Push only the IR cycle fields; backend data fusion overlays them onto
                    # simulation telemetry while this sensor is active.
                    payload = {
                        "source": "esp32",
                        "cycle_type": self.state,
                        "time_taken": round(live_time_taken, 2),
                        "timestamp": datetime.now().isoformat(),
                    }
                    requests.post(BACKEND_POST_URL, json=payload, timeout=1.0)
                    
                except requests.exceptions.ConnectionError:
                    pass
                except Exception as e:
                    print(f"Network error: {e}")
                    
                self.last_state_push = time.time()
                
            # Sample sensor smoothly at 20Hz 
            time.sleep(0.05) 

if __name__ == "__main__":
    node = IRCycleSensor()
    try:
        node.run()
    finally:
        if HAS_HW:
            GPIO.cleanup()
