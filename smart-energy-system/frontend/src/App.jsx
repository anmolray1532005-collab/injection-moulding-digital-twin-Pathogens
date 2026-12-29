import Dashboard from './components/Dashboard';
import { useWebSocket } from './hooks/useWebSocket';
import './index.css';

const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000/ws';

function getStatusClass(status) {
  const normalized = status.toLowerCase();
  if (normalized.includes('connected')) return 'connected';
  if (normalized.includes('reconnect') || normalized.includes('connecting')) return 'connecting';
  return 'error';
}

function App() {
  const { machineData, history, connectionStatus } = useWebSocket(WS_URL);
  const statusClass = getStatusClass(connectionStatus);

  return (
    <div className="app-container">
      <header className="app-header">
        <div className="header-title">
          <h1>Smart Energy Digital Twin</h1>
          <div className="subtitle">
            Real-Time Injection Molding Telemetry
            {machineData?.source ? ` · Source: ${machineData.source}` : ''}
          </div>
        </div>
        <div className="header-actions">
          {machineData?.status && (
            <div className={`machine-status-pill ${machineData.status.toLowerCase()}`}>
              System: {machineData.status.toUpperCase()}
            </div>
          )}
          <div className={`status-badge ${statusClass}`}>
            <span className="dot"></span> {connectionStatus}
          </div>
        </div>
      </header>

      <main className="app-main">
        {machineData ? (
          <Dashboard data={machineData} history={history} />
        ) : (
          <div className="loading-state">
            <div className="spinner"></div>
            <p>Awaiting Sensor Stream...</p>
            <small>Start the backend and run <code>python simulation/mock_controller.py</code> to stream live telemetry.</small>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
