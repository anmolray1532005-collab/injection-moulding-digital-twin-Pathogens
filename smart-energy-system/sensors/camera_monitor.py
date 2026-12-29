import cv2
import requests
import time
from datetime import datetime

# Backend destination for the camera state
BACKEND_URL = "http://127.0.0.1:8000/camera-status"

def monitor_machine():
    """
    Captures webcam/video feed and uses background subtraction to 
    detect if the machine is active/moving or currently idle.
    """
    # Initialize the video capture (0 for default webcam, or put a string for video file path)
    cap = cv2.VideoCapture(0)
    
    # Initialize MOG2 background subtractor which highlights moving pixels
    backSub = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=40, detectShadows=False)
    
    last_sent_time = time.time()
    send_interval = 2.0  # Seconds between backend updates
    
    print("Starting Machine Vision Sensor Core...")
    
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            print("Failed to capture image. Retrying...")
            time.sleep(2)
            continue
            
        # Get the foreground mask
        fg_mask = backSub.apply(frame)
        
        # Threshold to remove grey shadows and noise, keeping only solid motion
        _, thresh = cv2.threshold(fg_mask, 200, 255, cv2.THRESH_BINARY)
        
        # Find contours of moving regions
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        is_moving = False
        motion_area = 0
        
        for contour in contours:
            area = cv2.contourArea(contour)
            if area > 1000:  # Threshold area for legitimate motion vs static noise
                is_moving = True
                motion_area += area
                # Draw bounding box for visual feedback
                x, y, w, h = cv2.boundingRect(contour)
                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                
        # Determine logical status
        status = "Running" if is_moving else "Idle"
        
        # Overlay UI
        color = (0, 255, 0) if is_moving else (0, 0, 255)
        cv2.putText(frame, f"Machine Status: {status}", (20, 40), 
                    cv2.FONT_HERSHEY_SIMPLEX, 1, color, 3)
                    
        cv2.imshow("Industrial Twin Camera Sensor", frame)
        
        # Post Status to Backend periodically
        current_time = time.time()
        if current_time - last_sent_time >= send_interval:
            payload = {
                "sensor_type": "camera_motion",
                "status": status,
                "motion_pixel_area": float(motion_area),
                "timestamp": datetime.now().isoformat()
            }
            
            # Print strictly as logging console output
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Pushing to backend - Status: {status}")
            
            try:
                requests.post(BACKEND_URL, json=payload, timeout=2)
            except Exception as e:
                print(f"Backend connection error: {e}")
                
            last_sent_time = current_time
            
        # Press 'q' to quit
        if cv2.waitKey(30) & 0xFF == ord('q'):
            break
            
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    monitor_machine()
