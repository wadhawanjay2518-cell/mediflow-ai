export interface Facility {
  id: string;
  code: string;
  name: string;
  brief_alias?: string | null;
  facility_type: 'DH' | 'CHC' | 'PHC';
  lat: number;
  lng: number;
  cold_chain_capable: boolean;
  vehicle_capacity_units: number;
  equity_weight: number;
  remoteness_score: number;
  catchment_population: number;
}

export interface RoadEdge {
  id: string;
  from_id: string;
  to_id: string;
  distance_km: number;
  transit_hours: number;
  vehicle_capacity: number;
  cold_chain_capable: boolean;
  is_closed: boolean;
}

export interface Medicine {
  id: string;
  name: string;
  brief_alias?: string | null;
  category: string;
  ven: 'V' | 'E' | 'N';
  unit_cost_inr: number;
  shelf_life_days: number;
  lead_time_days: number;
  cold_chain: boolean;
  patients_per_unit: number;
  surge_profile: string;
}

export interface ForecastPoint {
  day_offset: number;
  date: string;
  predicted: number;
  lower_80: number;
  upper_80: number;
  lower_95: number;
  upper_95: number;
}

export interface DecisionExplanation {
  why_shortage_occurs: string;
  affected_facilities: string[];
  recommended_action: string;
  rejected_alternatives: string[];
  risk_if_no_action: string;
  grounded_mode?: string;
}

export interface StockoutRiskItem {
  facility_id: string;
  facility_name: string;
  facility_type: string;
  brief_alias?: string | null;
  medicine_id: string;
  medicine_name: string;
  medicine_alias?: string | null;
  ven: 'V' | 'E' | 'N';
  cold_chain: boolean;
  current_usable_stock: number;
  avg_daily_demand: number;
  demand_std: number;
  days_of_supply: number;
  expected_stockout_date?: string | null;
  prob_stockout_7d: number;
  prob_stockout_14d: number;
  risk_level: 'CRITICAL' | 'HIGH' | 'MODERATE' | 'LOW';
  model_used: string;
  backtest_mape: number;
  backtest_wape: number;
  equity_weight: number;
  priority_score: number;
  forecast_series: ForecastPoint[];
  explanation?: DecisionExplanation;
}

export interface ExpiryBatchRisk {
  batch_id: string;
  facility_id: string;
  facility_name: string;
  medicine_id: string;
  medicine_name: string;
  ven: 'V' | 'E' | 'N';
  quantity: number;
  expiry_date: string;
  days_to_expiry: number;
  fefo_consumed_before_expiry: number;
  projected_wasted_units: number;
  projected_wasted_value_inr: number;
  expiry_risk_score: number;
  recommended_action: 'Prioritise Dispensing' | 'Transfer' | 'Return to Supplier' | 'Healthy';
  explanation: string;
}

export interface RejectedAlternative {
  candidate_facility_id: string;
  candidate_facility_name: string;
  reason_code: string;
  reason_detail: string;
}

export interface TransferProposal {
  id: string;
  from_facility_id: string;
  from_facility_name: string;
  to_facility_id: string;
  to_facility_name: string;
  medicine_id: string;
  medicine_name: string;
  ven: 'V' | 'E' | 'N';
  cold_chain: boolean;
  batch_id: string;
  batch_days_to_expiry: number;
  quantity: number;
  distance_km: number;
  eta_hours: number;
  transport_cost_inr: number;
  equity_priority_score: number;
  ven_weight: number;
  facility_equity_weight: number;
  confidence_score: number;
  stockout_days_saved: number;
  expiry_units_saved: number;
  patients_protected: number;
  status: 'pending' | 'approved' | 'edited' | 'rejected';
  approved_quantity?: number | null;
  reason_code?: string | null;
  rejected_alternatives: RejectedAlternative[];
  explanation: DecisionExplanation;
}

export interface ProcurementItem {
  id: string;
  facility_id: string;
  facility_name: string;
  medicine_id: string;
  medicine_name: string;
  ven: 'V' | 'E' | 'N';
  current_usable_stock: number;
  avg_daily_demand: number;
  lead_time_days: number;
  service_level_pct: number;
  z_score: number;
  safety_stock: number;
  reorder_point: number;
  recommended_order_qty: number;
  budget_allocated_qty: number;
  estimated_cost_inr: number;
  order_by_date: string;
  transfer_bridge_needed: boolean;
  bridge_gap_days: number;
  priority_score: number;
  status: 'pending' | 'approved' | 'edited' | 'rejected';
  explanation: DecisionExplanation;
}

export interface CounterfactualDayPoint {
  day: number;
  date: string;
  reactive_stockouts: number;
  mediflow_stockouts: number;
  reactive_service_level: number;
  mediflow_service_level: number;
  reactive_cumulative_waste_inr: number;
  mediflow_cumulative_waste_inr: number;
}

export interface CounterfactualSummary {
  horizon_days: number;
  reactive_stockout_days: number;
  mediflow_stockout_days: number;
  stockout_days_avoided: number;
  reactive_patients_at_risk: number;
  mediflow_patients_at_risk: number;
  patients_at_risk_avoided: number;
  reactive_expiry_waste_inr: number;
  mediflow_expiry_waste_inr: number;
  expiry_waste_saved_inr: number;
  reactive_service_level_pct: number;
  mediflow_service_level_pct: number;
  service_level_improvement_pct: number;
  daily_series: CounterfactualDayPoint[];
}

export interface DataQualityAnomaly {
  id: string;
  record_type: string;
  facility_id: string;
  medicine_id: string;
  batch_id?: string | null;
  observed_value: string;
  expected_range: string;
  rule_triggered: string;
  severity: 'HIGH' | 'MEDIUM';
  status: 'quarantined' | 'resolved' | 'dismissed';
  detected_at: string;
}

export interface AuditLogEntry {
  id: number;
  timestamp: string;
  item_type: string;
  item_id: string;
  action: string;
  previous_qty?: number | null;
  new_qty?: number | null;
  reason_code: string;
  reviewer: string;
  notes?: string | null;
  scenario: string;
}

export interface StressTestParams {
  scenario: string;
  demand_surge_pct: number;
  supplier_delay_days: number;
  closed_road: string | null;
  budget_cap_inr: number;
}

export interface DashboardState {
  reference_date: string;
  scenario: string;
  scenario_description: string;
  stress_params: StressTestParams;
  headline: string;
  summary_counts: {
    total_facilities: number;
    total_medicines: number;
    predicted_stockouts_10d: number;
    preventable_by_transfers: number;
    need_orders: number;
    transfer_proposals: number;
    procurement_orders: number;
    expiry_at_risk_batches: number;
    quarantined_anomalies: number;
    avg_backtest_mape: number;
    avg_backtest_wape: number;
  };
  facilities: Facility[];
  medicines: Medicine[];
  road_edges: RoadEdge[];
  anomalies: DataQualityAnomaly[];
  stockout_risks: StockoutRiskItem[];
  expiry_risks: ExpiryBatchRisk[];
  transfer_proposals: TransferProposal[];
  procurement_plan: ProcurementItem[];
  counterfactual: CounterfactualSummary;
}

export interface CopilotResponse {
  answer: string;
  grounded_by: 'gemini' | 'deterministic_tool_engine';
  tool_calls: Array<{
    tool_name: string;
    arguments: Record<string, unknown>;
    result_summary: unknown;
  }>;
  calculation_steps: string[];
}
