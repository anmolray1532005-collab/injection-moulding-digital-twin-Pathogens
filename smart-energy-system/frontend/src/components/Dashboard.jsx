import React from 'react';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts';
import SimulationView from './SimulationView';
import ControlPanel from './ControlPanel';

const Dashboard = ({ data, history }) => {
  if (!data) return null;

  const isRunning = data.cycle_type !== 'Idle';
  const tempClass = data.temperature > 200 ? 'danger-text' : data.temperature > 180 ? 'warning-text' : '';
  const powerSavings =
    data.optimized_power_suggestion != null
      ? Math.max(0, data.total_power - data.optimized_power_suggestion)
      : null;

  return (
    <div className="dashboard fade-in">
      {/* TIER 1 — SENSING EDGE */}
      <div className="tier-section">
        <div className="tier-label">TIER 1 — SENSING EDGE (HARDWARE / SIMULATION)</div>

        <div className="dashboard-grid top-metrics">
          <div className="card highlight-card">
            <div className="card-header">
              <h3>Active Power (P)</h3>
              <div className={`state-indicator ${isRunning ? 'running' : 'idle'}`}>
                {isRunning && <span className="pulse"></span>}
                {isRunning ? 'RUNNING' : 'IDLE'}
              </div>
            </div>
            <div className="value primary-value">
              {data.total_power?.toFixed(2)} <span className="unit">kW</span>
            </div>
            <div className="hint-text">
              {data.optimized_power_suggestion != null
                ? `ML Target: ${data.optimized_power_suggestion.toFixed(2)} kW${powerSavings > 0 ? ` (−${powerSavings.toFixed(2)} kW)` : ''}`
                : 'Aggregated Process Load'}
            </div>
          </div>

          <div className="card">
            <h3>Cycle Status</h3>
            <div className="value">{data.cycle_type}</div>
            <div className="sub-value">
              {data.time_taken?.toFixed(2)}s elapsed
              {data.camera_status ? ` · Cam: ${data.camera_status}` : ''}
            </div>
          </div>

          <div className="card">
            <h3>Machine Core Temp</h3>
            <div className={`value ${tempClass}`}>
              {data.temperature?.toFixed(1)} <span className="unit">°C</span>
            </div>
            <div className="hint-text">
              Cooling: {data.cooling_temp?.toFixed(1)}°C (Δ {data.cooling_efficiency?.toFixed(1)}°C)
            </div>
          </div>

          <div className="card">
            <h3>Clamping Force</h3>
            <div className={`value ${data.clamping_force > 800 ? 'danger-text' : data.clamping_force > 700 ? 'warning-text' : ''}`}>
              {data.clamping_force?.toFixed(1)} <span className="unit">kN</span>
            </div>
            <div className="hint-text">Limit: ≤ 800 kN</div>
          </div>
        </div>

        <div className="dashboard-grid bifurcated-row">
          <div className="card">
            <h3>Power Waveform — Real-Time Load (kW)</h3>
            <div className="chart-wrapper">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={history} margin={{ top: 5, right: 5, left: -25, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="time" stroke="#64748B" fontSize={10} tickMargin={5} minTickGap={20} />
                  <YAxis stroke="#64748B" fontSize={10} domain={['auto', 'auto']} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#ffffff', borderColor: '#e2e8f0', borderRadius: '4px' }}
                    itemStyle={{ color: '#0f172a', fontWeight: 600, fontFamily: 'monospace' }}
                  />
                  <Line type="monotone" dataKey="power" name="Power (kW)" stroke="#3b82f6" strokeWidth={2} dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <SimulationView streamUrl="http://localhost:8080/stream?topic=/camera/image_raw" />
        </div>

        <ControlPanel />
      </div>

      {/* TIER 2 — DIGITAL TWIN SYNC */}
      <div className="tier-section">
        <div className="tier-label">TIER 2 — DIGITAL TWIN SYNC (ACTUAL ↔ DESIGN SPECS)</div>
        <div className="dashboard-grid bifurcated-row">
          <div className="card">
            <h3>Design Spec vs. Actual Parameters</h3>
            <div className="spec-grid">
              <div className="spec-row">
                <span className="spec-label">Clamping Force</span>
                <div>
                  <span className="spec-val">{data.clamping_force?.toFixed(1)} / 800 kN</span>
                  <span className={`spec-status ${data.clamping_force > 800 ? 'fail' : 'ok'}`}>
                    {data.clamping_force > 800 ? 'EXCEEDED' : 'OK'}
                  </span>
                </div>
              </div>

              <div className="spec-row">
                <span className="spec-label">Cooling Delta (ΔT)</span>
                <div>
                  <span className="spec-val">{data.cooling_efficiency?.toFixed(1)} °C (req ≥ 20)</span>
                  <span className={`spec-status ${data.cooling_efficiency < 20 ? 'fail' : 'ok'}`}>
                    {data.cooling_efficiency < 20 ? 'INEFFICIENT' : 'OK'}
                  </span>
                </div>
              </div>

              <div className="spec-row">
                <span className="spec-label">Core Temperature</span>
                <div>
                  <span className="spec-val">{data.temperature?.toFixed(1)} / 200 °C</span>
                  <span className={`spec-status ${data.temperature > 200 ? 'fail' : 'ok'}`}>
                    {data.temperature > 200 ? 'CRITICAL' : 'OK'}
                  </span>
                </div>
              </div>

              <div className="spec-row">
                <span className="spec-label">Power Load</span>
                <div>
                  <span className="spec-val">{data.total_power?.toFixed(1)} / 40 kW</span>
                  <span className={`spec-status ${data.total_power >= 40 ? 'fail' : 'ok'}`}>
                    {data.total_power >= 40 ? 'OVERLOAD' : 'OK'}
                  </span>
                </div>
              </div>

              <div className="spec-row">
                <span className="spec-label">ML Engine State</span>
                <div>
                  <span className="spec-val">
                    {data.ml_model_trained ? 'IsolationForest (Trained)' : 'Heuristic Warmup'}
                  </span>
                  <span className={`spec-status ${data.ml_anomaly_detected ? 'fail' : 'ok'}`}>
                    {data.ml_anomaly_detected ? 'ANOMALY' : 'SYNC'}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="card">
            <h3>Energy Optimization — Alerts &amp; Insights</h3>
            <ul className="alerts-list">
              {(!data.alerts || data.alerts.length === 0) && data.temperature <= 180 && data.clamping_force <= 700 ? (
                <li className="alert-item normal">
                  <span className="icon">✓</span>
                  Twin state operating nominally. No overrides recommended.
                </li>
              ) : (
                <>
                  {data.alerts && data.alerts.map((alert, idx) => (
                    <li key={`be-${idx}`} className="alert-item critical">
                      <span className="icon">!</span>
                      {alert.toUpperCase()}
                    </li>
                  ))}
                  {data.temperature > 180 && data.temperature <= 200 && (
                    <li className="alert-item warning">
                      <span className="icon">!</span>
                      Thermal limits nearing capacity (180–200 °C). Check cooling loop.
                    </li>
                  )}
                  {data.clamping_force > 700 && data.clamping_force <= 800 && (
                    <li className="alert-item warning">
                      <span className="icon">!</span>
                      Clamping force approaching 800 kN tolerance limit.
                    </li>
                  )}
                </>
              )}
              {data.optimized_power_suggestion != null && (
                <li className="alert-item info">
                  <span className="icon">i</span>
                  ML suggested target power: {data.optimized_power_suggestion.toFixed(2)} kW
                  {powerSavings > 0 ? ` (potential saving: ${powerSavings.toFixed(2)} kW)` : ''}
                </li>
              )}
            </ul>
          </div>
        </div>
      </div>

      {/* TIER 3 — LEAN OUTPUT & PROCESS LOAD */}
      <div className="tier-section">
        <div className="tier-label">TIER 3 — PROCESS LOAD DISTRIBUTION</div>
        <div className="card">
          <h3>Sub-Process / Thread Power Distribution</h3>
          {data.processes && data.processes.length > 0 ? (
            <div className="process-list">
              {data.processes.map((p, idx) => (
                <div key={idx} className="process-item">
                  <div className="process-info">
                    <span className="process-id">Process {p.process_id}</span>
                    <span className="process-power">{p.power?.toFixed(2)} kW</span>
                  </div>
                  <div className="power-bar-bg">
                    <div
                      className="power-bar-fill"
                      style={{
                        width: `${Math.min((p.power / 30) * 100, 100)}%`,
                        backgroundColor: p.power > 25 ? '#dc2626' : p.power > 18 ? '#d97706' : '#059669',
                      }}
                    ></div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="hint-text">No sub-process breakdown included in the latest telemetry packet.</p>
          )}
        </div>
      </div>
    </div>
  );
};

export default Dashboard;
