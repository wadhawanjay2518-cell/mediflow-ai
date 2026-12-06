"""Typed Pydantic schemas for MediFlow AI API and internal engine."""
from __future__ import annotations

from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field


class Facility(BaseModel):
    id: str
    code: str
    name: str
    brief_alias: Optional[str] = None  # e.g., "Facility A", "Facility B", "Facility C"
    facility_type: Literal["DH", "CHC", "PHC"]
    lat: float
    lng: float
    cold_chain_capable: bool
    vehicle_capacity_units: int
    equity_weight: float
    remoteness_score: float
    catchment_population: int


class RoadEdge(BaseModel):
    id: str
    from_id: str
    to_id: str
    distance_km: float
    transit_hours: float
    vehicle_capacity: int
    cold_chain_capable: bool
    is_closed: bool = False


class Medicine(BaseModel):
    id: str
    name: str
    brief_alias: Optional[str] = None  # e.g., "Medicine X", "Medicine Y", "Medicine Z"
    category: str
    ven: Literal["V", "E", "N"]
    unit_cost_inr: float
    shelf_life_days: int
    lead_time_days: int
    cold_chain: bool
    patients_per_unit: float
    surge_profile: str  # "monsoon", "respiratory", "dengue", "stable"


class BatchRecord(BaseModel):
    batch_id: str
    facility_id: str
    medicine_id: str
    quantity: int
    mfg_date: str
    expiry_date: str
    days_to_expiry: int
    unit_cost_inr: float
    quarantined: bool = False


class DataQualityAnomaly(BaseModel):
    id: str
    record_type: Literal["batch_inventory", "daily_consumption"]
    facility_id: str
    medicine_id: str
    batch_id: Optional[str] = None
    observed_value: str
    expected_range: str
    rule_triggered: str
    severity: Literal["HIGH", "MEDIUM"]
    status: Literal["quarantined", "resolved", "dismissed"] = "quarantined"
    detected_at: str


class ForecastPoint(BaseModel):
    day_offset: int
    date: str
    predicted: float
    lower_80: float
    upper_80: float
    lower_95: float
    upper_95: float


class StockoutRiskItem(BaseModel):
    facility_id: str
    facility_name: str
    facility_type: str
    brief_alias: Optional[str] = None
    medicine_id: str
    medicine_name: str
    medicine_alias: Optional[str] = None
    ven: Literal["V", "E", "N"]
    cold_chain: bool
    current_usable_stock: int
    avg_daily_demand: float
    demand_std: float
    days_of_supply: float
    expected_stockout_date: Optional[str] = None
    prob_stockout_7d: float
    prob_stockout_14d: float
    risk_level: Literal["CRITICAL", "HIGH", "MODERATE", "LOW"]
    model_used: str
    backtest_mape: float
    backtest_wape: float
    equity_weight: float
    priority_score: float
    forecast_series: List[ForecastPoint] = Field(default_factory=list)
    explanation: Optional[Dict[str, Any]] = None


class ExpiryBatchRisk(BaseModel):
    batch_id: str
    facility_id: str
    facility_name: str
    medicine_id: str
    medicine_name: str
    ven: Literal["V", "E", "N"]
    quantity: int
    expiry_date: str
    days_to_expiry: int
    fefo_consumed_before_expiry: int
    projected_wasted_units: int
    projected_wasted_value_inr: float
    expiry_risk_score: float
    recommended_action: Literal["Prioritise Dispensing", "Transfer", "Return to Supplier", "Healthy"]
    explanation: str


class RejectedAlternative(BaseModel):
    candidate_facility_id: str
    candidate_facility_name: str
    reason_code: str
    reason_detail: str


class TransferProposal(BaseModel):
    id: str
    from_facility_id: str
    from_facility_name: str
    to_facility_id: str
    to_facility_name: str
    medicine_id: str
    medicine_name: str
    ven: Literal["V", "E", "N"]
    cold_chain: bool
    batch_id: str
    batch_days_to_expiry: int
    quantity: int
    distance_km: float
    eta_hours: float
    transport_cost_inr: float
    equity_priority_score: float
    ven_weight: float
    facility_equity_weight: float
    confidence_score: float
    stockout_days_saved: float
    expiry_units_saved: int
    patients_protected: int
    status: Literal["pending", "approved", "edited", "rejected"] = "pending"
    approved_quantity: Optional[int] = None
    reason_code: Optional[str] = None
    rejected_alternatives: List[RejectedAlternative] = Field(default_factory=list)
    explanation: Dict[str, Any]


class ProcurementItem(BaseModel):
    id: str
    facility_id: str
    facility_name: str
    medicine_id: str
    medicine_name: str
    ven: Literal["V", "E", "N"]
    current_usable_stock: int
    avg_daily_demand: float
    lead_time_days: int
    service_level_pct: float
    z_score: float
    safety_stock: int
    reorder_point: int
    recommended_order_qty: int
    budget_allocated_qty: int
    estimated_cost_inr: float
    order_by_date: str
    transfer_bridge_needed: bool
    bridge_gap_days: float
    priority_score: float
    status: Literal["pending", "approved", "edited", "rejected"] = "pending"
    explanation: Dict[str, Any]


class CounterfactualDayPoint(BaseModel):
    day: int
    date: str
    reactive_stockouts: int
    mediflow_stockouts: int
    reactive_service_level: float
    mediflow_service_level: float
    reactive_cumulative_waste_inr: float
    mediflow_cumulative_waste_inr: float


class CounterfactualSummary(BaseModel):
    horizon_days: int = 30
    reactive_stockout_days: int
    mediflow_stockout_days: int
    stockout_days_avoided: int
    reactive_patients_at_risk: int
    mediflow_patients_at_risk: int
    patients_at_risk_avoided: int
    reactive_expiry_waste_inr: float
    mediflow_expiry_waste_inr: float
    expiry_waste_saved_inr: float
    reactive_service_level_pct: float
    mediflow_service_level_pct: float
    service_level_improvement_pct: float
    daily_series: List[CounterfactualDayPoint]


class StressTestParams(BaseModel):
    scenario: str = "Normal"
    demand_surge_pct: float = 0.0
    supplier_delay_days: int = 0
    closed_road: Optional[str] = None
    budget_cap_inr: float = 650000.0


class ApprovalActionRequest(BaseModel):
    item_type: Literal["transfer", "procurement"]
    item_id: str
    action: Literal["approve", "edit", "reject"]
    edited_quantity: Optional[int] = None
    reason_code: str = "CLINICAL_REVIEW_OK"
    reviewer: str = "Dr. A. Deshmukh (DMHO)"
    notes: Optional[str] = None


class AuditLogEntry(BaseModel):
    id: int
    timestamp: str
    item_type: str
    item_id: str
    action: str
    previous_qty: Optional[int]
    new_qty: Optional[int]
    reason_code: str
    reviewer: str
    notes: Optional[str]
    scenario: str


class CopilotRequest(BaseModel):
    question: str
    scenario: str = "Normal"
    demand_surge_pct: float = 0.0
    supplier_delay_days: int = 0
    closed_road: Optional[str] = None
    budget_cap_inr: float = 650000.0


class CopilotToolCall(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    result_summary: Any


class CopilotResponse(BaseModel):
    answer: str
    grounded_by: Literal["gemini", "deterministic_tool_engine"]
    tool_calls: List[CopilotToolCall]
    calculation_steps: List[str]
