import React, { useEffect, useRef, useState } from 'react';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const SLIDER_MIN = 0.0;
const SLIDER_MAX = 0.054;

const ControlPanel = () => {
  const [control, setControl] = useState({
    auto_cycle: true,
    cycle_speed: 1.0,
    slider_target: SLIDER_MIN,
    pusher_velocity: 0.0,
    emergency_stop: false,
  });
  const [feedback, setFeedback] = useState('');
  const [syncState, setSyncState] = useState('idle');

  const pendingPatchRef = useRef({});
  const timerRef = useRef(null);
  const inFlightRef = useRef(false);
  const draggingRef = useRef(false);

  useEffect(() => {
    fetch(`${API_URL}/control`)
      .then((res) => res.json())
      .then((data) => {
        if (!draggingRef.current) {
          setControl((prev) => ({ ...prev, ...data }));
        }
      })
      .catch(() => {});

    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const flushPatch = async (label) => {
    if (inFlightRef.current) {
      // Queue another flush right after the current request finishes
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => flushPatch(label), 60);
      return;
    }

    const patch = pendingPatchRef.current;
    if (!patch || Object.keys(patch).length === 0) return;
    pendingPatchRef.current = {};

    inFlightRef.current = true;
    setSyncState('syncing');
    try {
      const res = await fetch(`${API_URL}/control`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      });
      if (res.ok) {
        const body = await res.json();
        // Do not overwrite sliders while the user is actively dragging
        if (!draggingRef.current && Object.keys(pendingPatchRef.current).length === 0) {
          setControl((prev) => ({ ...prev, ...body.control }));
        }
        setSyncState('synced');
        if (label) setFeedback(label);
      } else {
        setSyncState('error');
        setFeedback('Backend rejected command');
      }
    } catch {
      setSyncState('error');
      setFeedback('Cannot reach backend API');
    } finally {
      inFlightRef.current = false;
      if (Object.keys(pendingPatchRef.current).length > 0) {
        flushPatch();
      }
    }
  };

  // Immediate send for buttons
  const sendImmediate = (patch, label) => {
    setControl((prev) => ({
      ...prev,
      ...patch,
      ...(patch.emergency_stop ? { auto_cycle: false, slider_target: SLIDER_MIN, pusher_velocity: 0.0 } : {}),
    }));
    pendingPatchRef.current = { ...pendingPatchRef.current, ...patch };
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    flushPatch(label);
  };

  // Throttled send for sliders so dragging stays 60 FPS with zero HTTP flooding
  const sendThrottled = (patch, label) => {
    setControl((prev) => ({ ...prev, ...patch }));
    pendingPatchRef.current = { ...pendingPatchRef.current, ...patch };
    if (label) setFeedback(label);
    if (!timerRef.current) {
      timerRef.current = setTimeout(() => {
        timerRef.current = null;
        flushPatch();
      }, 100);
    }
  };

  const endDrag = () => {
    draggingRef.current = false;
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    flushPatch();
  };

  return (
    <div className="card control-panel">
      <div className="card-header">
        <h3>Gazebo Digital Twin Controls (Slider &amp; Pusher)</h3>
        <div className={`control-mode-pill ${control.emergency_stop ? 'estop' : control.auto_cycle ? 'auto' : 'manual'}`}>
          {control.emergency_stop ? 'E-STOP ACTIVE' : control.auto_cycle ? 'AUTO CYCLE' : 'MANUAL MODE'}
        </div>
      </div>

      <div className="control-grid">
        <div className="control-group">
          <div className="control-buttons">
            <button
              type="button"
              className={`ctrl-btn ${control.auto_cycle && !control.emergency_stop ? 'active' : ''}`}
              onClick={() => sendImmediate({ emergency_stop: false, auto_cycle: true }, 'Auto molding cycle resumed')}
            >
              Auto Cycle
            </button>
            <button
              type="button"
              className={`ctrl-btn ${!control.auto_cycle && !control.emergency_stop ? 'active' : ''}`}
              onClick={() => sendImmediate({ emergency_stop: false, auto_cycle: false }, 'Switched to manual control')}
            >
              Manual
            </button>
            <button
              type="button"
              className="ctrl-btn"
              onClick={() => sendImmediate({ emergency_stop: false, auto_cycle: false, slider_target: SLIDER_MIN }, 'Opening mold slider (0 mm)')}
            >
              Open Mold
            </button>
            <button
              type="button"
              className="ctrl-btn"
              onClick={() => sendImmediate({ emergency_stop: false, auto_cycle: false, slider_target: SLIDER_MAX }, 'Closing mold slider (54 mm)')}
            >
              Close Mold
            </button>
            <button
              type="button"
              className="ctrl-btn accent"
              onClick={() =>
                sendImmediate(
                  { emergency_stop: false, auto_cycle: false, slider_target: SLIDER_MAX, pusher_velocity: 6.0 },
                  'Injection active (closed + 6.0 rad/s screw)'
                )
              }
            >
              Run Injection
            </button>
            <button
              type="button"
              className="ctrl-btn danger"
              onClick={() => sendImmediate({ emergency_stop: true }, 'EMERGENCY STOP triggered')}
            >
              E-Stop
            </button>
          </div>
        </div>

        <div className="control-sliders">
          <label className="slider-row">
            <div className="slider-meta">
              <span>Auto Cycle Speed</span>
              <span className="slider-val">{control.cycle_speed.toFixed(2)}×</span>
            </div>
            <input
              type="range"
              min="0.25"
              max="3.0"
              step="0.25"
              value={control.cycle_speed}
              onPointerDown={() => { draggingRef.current = true; }}
              onPointerUp={endDrag}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                sendThrottled({ cycle_speed: v }, `Cycle speed: ${v.toFixed(2)}x`);
              }}
            />
          </label>

          <label className="slider-row">
            <div className="slider-meta">
              <span>Mold Slider Position (Manual)</span>
              <span className="slider-val">{(control.slider_target * 1000).toFixed(1)} mm</span>
            </div>
            <input
              type="range"
              min={SLIDER_MIN}
              max={SLIDER_MAX}
              step="0.002"
              value={control.slider_target}
              onPointerDown={() => { draggingRef.current = true; }}
              onPointerUp={endDrag}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                sendThrottled(
                  { emergency_stop: false, auto_cycle: false, slider_target: v },
                  `Slider target: ${(v * 1000).toFixed(1)} mm`
                );
              }}
            />
          </label>

          <label className="slider-row">
            <div className="slider-meta">
              <span>Pusher Screw Speed (Manual)</span>
              <span className="slider-val">{control.pusher_velocity.toFixed(1)} rad/s</span>
            </div>
            <input
              type="range"
              min="0"
              max="10"
              step="0.5"
              value={control.pusher_velocity}
              onPointerDown={() => { draggingRef.current = true; }}
              onPointerUp={endDrag}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                sendThrottled(
                  { emergency_stop: false, auto_cycle: false, pusher_velocity: v },
                  `Pusher speed: ${v.toFixed(1)} rad/s`
                );
              }}
            />
          </label>
        </div>
      </div>

      <div className="control-feedback">
        <span>{feedback || 'Ready — controls sync directly to Gazebo.'}</span>
        <span>{syncState === 'syncing' ? 'Syncing…' : syncState === 'error' ? 'Sync error' : 'Live'}</span>
      </div>
    </div>
  );
};

export default ControlPanel;
