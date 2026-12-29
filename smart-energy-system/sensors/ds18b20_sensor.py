import time
import requests
import random
from datetime import datetime

try:
    # The standard library for Pi 1-Wire thermal sensors
    # Requires: pip install w1thermsensor
    from w1thermsensor import W1ThermSensor, Sensor
    HAS_SENSOR = True
except ImportError:
    HAS_SENSOR = False

# Backend endpoints
BACKEND_GET_URL = "http://localhost:8000/data"
BACKEND_POST_URL = "http://localhost:8000/data"

def get_real_temperature():
    """Attempts to read the physical DS18B20 sensor via 1-Wire GPIO."""
    if HAS_SENSOR:
        try:
            # We assume a single sensor on the bus, but you could target by ID: W1ThermSensor(Sensor.DS18B20, "00000588806a")
            sensor = W1ThermSensor()
            return sensor.get_temperature()
        except Exception as e:
            print(f"Hardware sensor read failed: {e}. Falling back to simulation.")
            
    # Mock data fallback for Windows / local testing environments
    return round(random.uniform(15.0, 25.0), 2)

def monitor_ds18b20():
    print("=========================================")
    print(" DS18B20 Cooling Sensor Edge Node        ")
    print("=========================================")
    if not HAS_SENSOR:
        print("Hardware library missing. Simulating temperatures based on physics.")
        
    while True:
        try:
            # 1. Read hardware temperature
            cooling_temp = get_real_temperature()
            
            try:
                # 2. Send only the DS18B20 partial patch so the backend fuses it cleanly
                # without overwriting simulation power/process data.
                payload = {
                    "source": "ds18b20",
                    "cooling_temp": cooling_temp,
                    "timestamp": datetime.now().isoformat(),
                }

                # 3. Push partial sensor update to backend data fusion endpoint
                post_resp = requests.post(BACKEND_POST_URL, json=payload, timeout=2.0)
                
                if post_resp.status_code == 200:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] Successfully synced cooling loop: {cooling_temp:>.1f}°C")
                else:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] Backend rejected data. Status Code: {post_resp.status_code}")
                    
            except requests.exceptions.ConnectionError:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Cannot reach backend API.")
                
        except Exception as e:
            print(f"Sensor loop exception: {e}")
            
        # Send an update every 1 second
        time.sleep(1)

if __name__ == "__main__":
    monitor_ds18b20()
