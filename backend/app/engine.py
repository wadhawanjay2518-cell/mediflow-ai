"""Unified MediFlow AI state orchestrator connecting data, ML, OR-Tools, counterfactuals, and SQLite."""
from __future__ import annotations

from datetime import timedelta
from functools import lru_cache
from typing import Dict, Any, List, Optional

import pandas as pd

from .config import REFERENCE_DATE, SCENARIO_PRESETS
from .counterfactual import run_counterfactual_simulation
from .data_generator import (
    build_facilities,
    build_medicines,
    build_road_edges,
    generate_batch_inventory,
    generate_raw_consumption_history,
)
from .data_quality import run_data_quality_guard
from .db import get_anomaly_statuses, get_decisions_for_scenario
from .expiry import simulate_fefo_expiry
from .explainer import enrich_explanations
from .forecasting import compute_stockout_risks
from .optimizer import solve_global_redistribution
from .procurement import compute_procurement_plan
from .schemas import StressTestParams


@lru_cache(maxsize=1)
def get_base_consumption_df() -> pd.DataFrame:
    facilities = build_facilities()
    medicines = build_medicines()
    df, _ = generate_raw_consumption_history(facilities, medicines)
    return df


def compute_platform_state(params: StressTestParams) -> Dict[str, Any]:
    """
    Execute the complete MediFlow AI pipeline end-to-end:
      1. Seeded network + medicines + raw consumption + batch inventory
      2. Data-Quality Guard (quarantine anomalies before modeling)
      3. Probabilistic demand forecasting + backtest MAPE/WAPE
      4. Batch-level FEFO expiry simulation
      5. Global OR-Tools MILP redistribution
      6. Procurement planning (ROP, safety stock, budget cap, bridge flags)
      7. Grounded explanations & SQLite decision overlay
      8. 30-day Counterfactual simulation
    """
    preset = SCENARIO_PRESETS.get(params.scenario, SCENARIO_PRESETS["Normal"])
    closed_road = params.closed_road if params.closed_road is not None else preset["closed_road"]

    facilities = build_facilities()
    medicines = build_medicines()
    edges = build_road_edges(closed_road=closed_road)
    raw_df = get_base_consumption_df()
    raw_batches = generate_batch_inventory(facilities, medicines, raw_df, scenario=params.scenario)

    clean_batches, clean_df, anomalies = run_data_quality_guard(raw_batches, raw_df)
    anom_statuses = get_anomaly_statuses()
    for a in anomalies:
        if a.id in anom_statuses:
            a.status = anom_statuses[a.id]

    risks = compute_stockout_risks(
        facilities=facilities,
        medicines=medicines,
        clean_batches=clean_batches,
        clean_consumption_df=clean_df,
        scenario=params.scenario,
        demand_surge_pct=params.demand_surge_pct,
    )

    expiry_risks = simulate_fefo_expiry(
        clean_batches=clean_batches,
        risks=risks,
        facilities=facilities,
        medicines=medicines,
    )

    transfers = solve_global_redistribution(
        facilities=facilities,
        medicines=medicines,
        edges=edges,
        clean_batches=clean_batches,
        risks=risks,
        expiry_risks=expiry_risks,
    )

    procurement = compute_procurement_plan(
        facilities=facilities,
        medicines=medicines,
        risks=risks,
        transfers=transfers,
        supplier_delay_days=params.supplier_delay_days,
        budget_cap_inr=params.budget_cap_inr,
    )

    # Apply persisted SQLite approval decisions for this scenario
    decisions = get_decisions_for_scenario(params.scenario)
    for t in transfers:
        dec = decisions.get(("transfer", t.id))
        if dec:
            t.status = dec["status"]
            t.approved_quantity = dec["approved_quantity"]
            t.reason_code = dec["reason_code"]
    for po in procurement:
        dec = decisions.get(("procurement", po.id))
        if dec:
            po.status = dec["status"]
            if dec["approved_quantity"] is not None:
                po.budget_allocated_qty = dec["approved_quantity"]

    enrich_explanations(risks, transfers, procurement, medicines)

    counterfactual = run_counterfactual_simulation(
        clean_batches=clean_batches,
        risks=risks,
        transfers=transfers,
        procurement=procurement,
        medicines=medicines,
        horizon_days=30,
    )

    # Compute dynamic "Today's Risks" headline metrics
    ten_day_risks = [r for r in risks if r.days_of_supply <= 10.0 or r.prob_stockout_14d >= 0.50]
    transfer_covered_keys = {(t.to_facility_id, t.medicine_id) for t in transfers if t.status != "rejected"}
    preventable_by_transfer = sum(
        1 for r in ten_day_risks if (r.facility_id, r.medicine_id) in transfer_covered_keys
    )
    need_orders = max(0, len(ten_day_risks) - preventable_by_transfer)

    if len(ten_day_risks) == 0:
        headline = "0 critical stockouts predicted in the next 10 days. District buffer stock is stable."
    else:
        headline = (
            f"{len(ten_day_risks)} stockouts predicted in the next 10 days. "
            f"{preventable_by_transfer} preventable by transfers, {need_orders} need orders."
        )

    avg_mape = round(sum(r.backtest_mape for r in risks) / max(1, len(risks)), 1)
    avg_wape = round(sum(r.backtest_wape for r in risks) / max(1, len(risks)), 1)

    return {
        "reference_date": REFERENCE_DATE.isoformat(),
        "scenario": params.scenario,
        "scenario_description": preset["description"],
        "stress_params": params.model_dump(),
        "headline": headline,
        "summary_counts": {
            "total_facilities": len(facilities),
            "total_medicines": len(medicines),
            "predicted_stockouts_10d": len(ten_day_risks),
            "preventable_by_transfers": preventable_by_transfer,
            "need_orders": need_orders,
            "transfer_proposals": len(transfers),
            "procurement_orders": len(procurement),
            "expiry_at_risk_batches": sum(1 for e in expiry_risks if e.projected_wasted_units > 0),
            "quarantined_anomalies": sum(1 for a in anomalies if a.status == "quarantined"),
            "avg_backtest_mape": avg_mape,
            "avg_backtest_wape": avg_wape,
        },
        "facilities": facilities,
        "medicines": medicines,
        "road_edges": edges,
        "batches": clean_batches,
        "anomalies": anomalies,
        "stockout_risks": risks,
        "expiry_risks": expiry_risks,
        "transfer_proposals": transfers,
        "procurement_plan": procurement,
        "counterfactual": counterfactual,
    }
