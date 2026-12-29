import React, { useState } from 'react';

const SimulationView = ({ streamUrl = "http://localhost:8080/stream?topic=/camera/image_raw" }) => {
  const [hasError, setHasError] = useState(false);

  return (
    <div className="card simulation-card fade-in">
      <h3>Digital Twin Simulation</h3>
      <div className="video-container">
        {!hasError ? (
          <img 
            src={streamUrl} 
            alt="Live Simulation Feed" 
            className="video-stream"
            onError={() => setHasError(true)}
          />
        ) : (
          <div className="video-offline">
            <div className="icon">📡</div>
            <p>Simulation Feed Offline</p>
            <small>Awaiting MJPEG Video Server at:<br/>{streamUrl}</small>
          </div>
        )}
      </div>
    </div>
  );
};

export default SimulationView;
