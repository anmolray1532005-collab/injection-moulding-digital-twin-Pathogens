from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class ProcessData(BaseModel):
    """Power draw reading for an individual machine sub-process/thread."""
    process_id: int
    power: float


class MachineData(BaseModel):
    """Raw incoming telemetry payload fused from simulation and/or hardware sensors."""
    processes: List[ProcessData] = Field(default_factory=list)
    total_power: float = 0.0
    time_taken: float = 0.0
    temperature: float = 25.0
    cooling_temp: float = 20.0
    cycle_type: str = "Idle"
    clamping_force: float = 0.0
    timestamp: Optional[datetime] = None


class ProcessedMachineData(BaseModel):
    """Validated, enriched telemetry broadcast over WebSocket to the dashboard."""
    processes: List[ProcessData] = Field(default_factory=list)
    total_power: float
    cooling_efficiency: float
    temperature: float
    cooling_temp: float
    cycle_type: str
    clamping_force: float
    time_taken: float
    alerts: List[str]
    status: str
    source: str = "simulation"
    optimized_power_suggestion: Optional[float] = None
    ml_anomaly_detected: bool = False
    ml_model_trained: bool = False
    camera_status: Optional[str] = None
    timestamp: Optional[datetime] = None
