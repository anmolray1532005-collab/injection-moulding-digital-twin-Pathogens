import { useState, useEffect, useRef } from 'react';

export const useWebSocket = (url) => {
  const [machineData, setMachineData] = useState(null);
  const [history, setHistory] = useState([]);
  const [connectionStatus, setConnectionStatus] = useState('Connecting...');
  
  // Ref structure to accurately track mounting and prevent dangling reconnect closures
  const isMounted = useRef(true);

  useEffect(() => {
    isMounted.current = true;
    let ws = null;
    let reconnectTimeout = null;

    const establishConnection = () => {
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (!isMounted.current) return;
        console.log('WebSocket Connected');
        setConnectionStatus('Connected');
      };

      ws.onmessage = (event) => {
        if (!isMounted.current) return;
        
        try {
          const data = JSON.parse(event.data);
          
          // Update the localized real-time snapshot
          setMachineData(data);
          
          // Construct the graphical history pipeline array
          setHistory((prevHistory) => {
            const now = new Date();
            const timeStr = `${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}:${now.getSeconds().toString().padStart(2, '0')}`;
            
            const updatedHistory = [...prevHistory, {
              time: timeStr,
              power: data.total_power,
              temperature: data.temperature
            }];
            
            if (updatedHistory.length > 30) {
              return updatedHistory.slice(updatedHistory.length - 30);
            }
            return updatedHistory;
          });
          
        } catch (err) {
          console.error("Failed to parse incoming WebSocket data", err);
        }
      };

      ws.onclose = () => {
        if (!isMounted.current) return;
        
        console.log('WebSocket Connection Dropped. Attempting automatic reconnect in 3s...');
        setConnectionStatus('Reconnecting...');
        
        // Automatic Reconnect Mechanism
        reconnectTimeout = setTimeout(() => {
          establishConnection();
        }, 3000);
      };
      
      ws.onerror = (error) => {
        if (!isMounted.current) return;
        console.error('WebSocket Error:', error);
        setConnectionStatus('Error');
        // Note: onerror always reliably triggers onclose immediately after,
        // so the actual reconnection logic is safely isolated in onclose.
      };
    };

    // Spin up initial block
    establishConnection();

    // Cleanup sequence when component unmounts locally
    return () => {
      isMounted.current = false;
      if (reconnectTimeout) clearTimeout(reconnectTimeout);
      if (ws) ws.close();
    };
  }, [url]);

  return { machineData, history, connectionStatus };
};
