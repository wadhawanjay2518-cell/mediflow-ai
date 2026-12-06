"""FastAPI entrypoint for MediFlow AI backend."""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .config import DEFAULT_BUDGET_CAP_INR, SCENARIO_PRESETS
from .copilot import answer_copilot_question
from .db import (
    get_audit_log,
    init_db,
    reset_decisions,
    save_decision,
    set_anomaly_status,
)
from .engine import compute_platform_state
from .schemas import (
    ApprovalActionRequest,
    CopilotRequest,
    StressTestParams,
)

app = FastAPI(
    title="MediFlow AI API",
    description="Proactive Medicine Supply Intelligence Platform (Simulated District Network)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _on_startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "mediflow-ai", "mode": "simulated"}


@app.get("/api/scenarios")
def list_scenarios() -> dict:
    return {"scenarios": list(SCENARIO_PRESETS.values())}


@app.get("/api/dashboard")
def get_dashboard(
    scenario: str = Query("Normal"),
    demand_surge_pct: Optional[float] = Query(None),
    supplier_delay_days: Optional[int] = Query(None),
    closed_road: Optional[str] = Query(None),
    budget_cap_inr: Optional[float] = Query(None),
) -> dict:
    preset = SCENARIO_PRESETS.get(scenario, SCENARIO_PRESETS["Normal"])
    params = StressTestParams(
        scenario=preset["name"],
        demand_surge_pct=demand_surge_pct if demand_surge_pct is not None else preset["demand_surge_pct"],
        supplier_delay_days=supplier_delay_days if supplier_delay_days is not None else preset["supplier_delay_days"],
        closed_road=closed_road if closed_road != "" else preset["closed_road"],
        budget_cap_inr=budget_cap_inr if budget_cap_inr is not None else DEFAULT_BUDGET_CAP_INR,
    )
    return compute_platform_state(params)


@app.post("/api/stress-test")
def run_stress_test(params: StressTestParams) -> dict:
    if params.scenario not in SCENARIO_PRESETS:
        raise HTTPException(status_code=400, detail=f"Unknown scenario: {params.scenario}")
    return compute_platform_state(params)


@app.post("/api/approvals")
def submit_approval(
    req: ApprovalActionRequest,
    scenario: str = Query("Normal"),
) -> dict:
    state = compute_platform_state(
        StressTestParams(
            scenario=scenario,
            demand_surge_pct=SCENARIO_PRESETS.get(scenario, SCENARIO_PRESETS["Normal"])["demand_surge_pct"],
            supplier_delay_days=SCENARIO_PRESETS.get(scenario, SCENARIO_PRESETS["Normal"])["supplier_delay_days"],
            closed_road=SCENARIO_PRESETS.get(scenario, SCENARIO_PRESETS["Normal"])["closed_road"],
        )
    )
    prev_qty: Optional[int] = None
    if req.item_type == "transfer":
        match = next((t for t in state["transfer_proposals"] if t.id == req.item_id), None)
        if not match:
            raise HTTPException(status_code=404, detail=f"Transfer {req.item_id} not found")
        prev_qty = match.quantity
    else:
        match = next((p for p in state["procurement_plan"] if p.id == req.item_id), None)
        if not match:
            raise HTTPException(status_code=404, detail=f"Procurement item {req.item_id} not found")
        prev_qty = match.budget_allocated_qty

    new_qty = (
        req.edited_quantity
        if req.action == "edit" and req.edited_quantity is not None
        else (0 if req.action == "reject" else prev_qty)
    )
    entry = save_decision(
        scenario=scenario,
        item_type=req.item_type,
        item_id=req.item_id,
        action=req.action,
        previous_qty=prev_qty,
        new_qty=new_qty,
        reason_code=req.reason_code,
        reviewer=req.reviewer,
        notes=req.notes,
    )
    return {"status": "saved", "audit_entry": entry}


@app.get("/api/audit-log")
def fetch_audit_log(limit: int = Query(100, ge=1, le=500)) -> dict:
    return {"entries": get_audit_log(limit=limit)}


@app.post("/api/anomalies/{anomaly_id}/resolve")
def resolve_anomaly(anomaly_id: str, status: str = Query("resolved")) -> dict:
    if status not in ("resolved", "dismissed", "quarantined"):
        raise HTTPException(status_code=400, detail="Invalid anomaly status")
    set_anomaly_status(anomaly_id, status)
    return {"anomaly_id": anomaly_id, "status": status}


@app.post("/api/seed")
def seed_database() -> dict:
    reset_decisions()
    return {"status": "seeded"}


@app.post("/api/copilot")
def copilot_endpoint(req: CopilotRequest):
    return answer_copilot_question(req)
