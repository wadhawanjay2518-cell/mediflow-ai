"""Ask MediFlow Copilot: tool-calling assistant grounded strictly in computed platform state."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

import httpx

from .config import DONOR_SAFETY_DAYS, MIN_EXPIRY_AFTER_ARRIVAL_DAYS
from .engine import compute_platform_state
from .optimizer import _compute_shortest_paths
from .schemas import (
    CopilotRequest,
    CopilotResponse,
    CopilotToolCall,
    StressTestParams,
)


def _match_medicine(state: Dict[str, Any], query: str) -> Optional[str]:
    q = query.lower()
    for m in state["medicines"]:
        if (
            m.id.lower() in q
            or m.name.lower().split()[0] in q
            or (m.brief_alias and m.brief_alias.lower() in q)
            or ("ors" in q and "ors" in m.name.lower())
            or ("snake" in q and "snake" in m.name.lower())
            or ("arv" in q and "arv" in m.name.lower())
        ):
            return m.id
    return None


def _match_facility(state: Dict[str, Any], query: str) -> Optional[str]:
    q = query.lower()
    for f in state["facilities"]:
        if (
            f.id.lower() in q
            or (f.brief_alias and f.brief_alias.lower() in q)
            or f.name.lower().split()[0] in q
            or (f.id == "CHC-02" and ("chc-2" in q or "chc 2" in q))
            or (f.id == "CHC-01" and ("chc-1" in q or "chc 1" in q))
            or (f.id == "CHC-03" and ("chc-3" in q or "chc 3" in q))
        ):
            return f.id
    return None


# --- Platform Tool Functions ---

def tool_get_forecast(
    state: Dict[str, Any],
    medicine_id: Optional[str] = None,
    facility_id: Optional[str] = None,
    facility_type: Optional[str] = None,
    max_days: float = 14.0,
) -> Dict[str, Any]:
    """Return probabilistic forecasts and stockout dates matching filters."""
    items = []
    for r in state["stockout_risks"]:
        if medicine_id and r.medicine_id != medicine_id:
            continue
        if facility_id and r.facility_id != facility_id:
            continue
        if facility_type and r.facility_type != facility_type:
            continue
        if r.days_of_supply <= max_days or facility_id or medicine_id:
            items.append(
                {
                    "facility_id": r.facility_id,
                    "facility_name": r.facility_name,
                    "medicine_id": r.medicine_id,
                    "medicine_name": r.medicine_name,
                    "usable_stock": r.current_usable_stock,
                    "avg_daily_demand": r.avg_daily_demand,
                    "days_of_supply": r.days_of_supply,
                    "expected_stockout_date": r.expected_stockout_date,
                    "prob_stockout_7d": r.prob_stockout_7d,
                    "prob_stockout_14d": r.prob_stockout_14d,
                    "backtest_wape": r.backtest_wape,
                }
            )
    items.sort(key=lambda x: x["days_of_supply"])
    return {"count": len(items), "forecasts": items[:8]}


def tool_find_donors(
    state: Dict[str, Any],
    medicine_id: str,
    target_facility_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Find eligible donor facilities above safety stock or holding near-expiry stock."""
    med = next((m for m in state["medicines"] if m.id == medicine_id), None)
    if not med:
        return {"error": f"Unknown medicine {medicine_id}"}

    donors = []
    risk_map = {(r.facility_id, r.medicine_id): r for r in state["stockout_risks"]}
    paths = _compute_shortest_paths(
        state["facilities"], state["road_edges"], require_cold_chain=med.cold_chain
    )

    for fac in state["facilities"]:
        if fac.id == target_facility_id:
            continue
        r = risk_map.get((fac.id, medicine_id))
        if not r or r.current_usable_stock <= 0:
            continue
        safety_units = int(round(DONOR_SAFETY_DAYS * r.avg_daily_demand))
        excess = max(0, r.current_usable_stock - safety_units)
        route_ok = True if not target_facility_id else (fac.id, target_facility_id) in paths
        dist = paths[(fac.id, target_facility_id)][0] if (target_facility_id and route_ok) else None
        eta = paths[(fac.id, target_facility_id)][1] if (target_facility_id and route_ok) else None
        if excess > 0:
            donors.append(
                {
                    "donor_id": fac.id,
                    "donor_name": fac.name,
                    "usable_stock": r.current_usable_stock,
                    "safety_floor_units": safety_units,
                    "donatable_excess": excess,
                    "days_of_supply": r.days_of_supply,
                    "route_feasible": route_ok,
                    "distance_km": dist,
                    "eta_hours": eta,
                }
            )
    donors.sort(key=lambda x: (-int(x["route_feasible"]), -x["donatable_excess"]))
    return {"medicine": med.name, "cold_chain": med.cold_chain, "donors": donors[:5]}


def tool_simulate_transfer(
    state: Dict[str, Any],
    from_facility_id: str,
    to_facility_id: str,
    medicine_id: str,
    quantity: int,
) -> Dict[str, Any]:
    """Simulate feasibility, ETA, cold-chain, safety floor, and days-of-supply impact of a transfer."""
    med = next((m for m in state["medicines"] if m.id == medicine_id), None)
    fac_map = {f.id: f for f in state["facilities"]}
    if not med or from_facility_id not in fac_map or to_facility_id not in fac_map:
        return {"feasible": False, "reason": "Invalid facility or medicine ID"}

    paths = _compute_shortest_paths(
        state["facilities"], state["road_edges"], require_cold_chain=med.cold_chain
    )
    if (from_facility_id, to_facility_id) not in paths:
        return {
            "feasible": False,
            "reason": "No open road corridor supporting cold-chain requirement"
            if med.cold_chain
            else "Road corridor closed or unreachable",
        }

    dist, hrs, cap, _ = paths[(from_facility_id, to_facility_id)]
    risk_map = {(r.facility_id, r.medicine_id): r for r in state["stockout_risks"]}
    src_r = risk_map.get((from_facility_id, medicine_id))
    dst_r = risk_map.get((to_facility_id, medicine_id))
    if not src_r or not dst_r:
        return {"feasible": False, "reason": "No inventory tracking record for this pair."}

    src_post = src_r.current_usable_stock - quantity
    src_post_dos = round(src_post / max(0.2, src_r.avg_daily_demand), 1)
    dst_post = dst_r.current_usable_stock + quantity
    dst_post_dos = round(dst_post / max(0.2, dst_r.avg_daily_demand), 1)

    feasible = (
        quantity <= cap
        and src_post >= 0
        and src_post_dos >= DONOR_SAFETY_DAYS
    )
    return {
        "feasible": feasible,
        "medicine": med.name,
        "from": fac_map[from_facility_id].name,
        "to": fac_map[to_facility_id].name,
        "quantity": quantity,
        "distance_km": dist,
        "eta_hours": hrs,
        "route_capacity": cap,
        "donor_post_days_supply": src_post_dos,
        "recipient_before_days_supply": dst_r.days_of_supply,
        "recipient_after_days_supply": dst_post_dos,
        "reason": "Passes safety stock, vehicle cap, and cold-chain constraints."
        if feasible
        else f"Violates constraint: donor post-transfer cover {src_post_dos:.1f}d (min {DONOR_SAFETY_DAYS}d) or cap {cap}u.",
    }


def tool_explain_alert(
    state: Dict[str, Any],
    facility_id: Optional[str] = None,
    medicine_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return grounded explanation and matched transfer/procurement actions for an alert."""
    matches = [
        r
        for r in state["stockout_risks"]
        if (not facility_id or r.facility_id == facility_id)
        and (not medicine_id or r.medicine_id == medicine_id)
    ]
    if not matches:
        return {"found": False, "message": "No matching risk alert found."}
    top = matches[0]
    related_transfers = [
        {
            "id": t.id,
            "from": t.from_facility_name,
            "to": t.to_facility_name,
            "qty": t.quantity,
            "eta_hours": t.eta_hours,
            "cost_inr": t.transport_cost_inr,
        }
        for t in state["transfer_proposals"]
        if t.to_facility_id == top.facility_id and t.medicine_id == top.medicine_id
    ]
    return {
        "found": True,
        "facility": top.facility_name,
        "medicine": top.medicine_name,
        "days_of_supply": top.days_of_supply,
        "prob_stockout_14d": top.prob_stockout_14d,
        "explanation": top.explanation,
        "transfers": related_transfers,
    }


def _try_gemini_synthesis(
    question: str,
    tool_calls: List[CopilotToolCall],
) -> Optional[str]:
    """Optionally synthesize natural-language summary via Gemini API using computed tool outputs."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None
    try:
        context_json = json.dumps(
            [tc.model_dump() for tc in tool_calls], indent=2, default=str
        )
        prompt = (
            "You are MediFlow AI, a cautious medical supply chain copilot. "
            "Answer the user's question ONLY using the verified tool outputs below. "
            "NEVER invent any numbers, dates, or facility names not present in the tool results. "
            "Keep your response concise, actionable, and remind that recommendations are proposals for authorised personnel.\n\n"
            f"User Question: {question}\n\nVerified Tool Outputs:\n{context_json}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
        resp = httpx.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=10.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return text.strip()
    except Exception:
        return None
    return None


def answer_copilot_question(req: CopilotRequest) -> CopilotResponse:
    """Execute tool-calling copilot over platform functions and return grounded answer + trace."""
    q = req.question.strip()
    ql = q.lower()

    base_params = StressTestParams(
        scenario=req.scenario,
        demand_surge_pct=req.demand_surge_pct,
        supplier_delay_days=req.supplier_delay_days,
        closed_road=req.closed_road,
        budget_cap_inr=req.budget_cap_inr,
    )
    state = compute_platform_state(base_params)

    tool_calls: List[CopilotToolCall] = []
    calc_steps: List[str] = []

    # Case 1: Road closure what-if simulation ("What if the road to CHC-2 closes?")
    if "road" in ql and ("close" in ql or "block" in ql or "cut" in ql):
        target_road = "DH-01->CHC-02"
        if "chc-1" in ql or "sinnar" in ql:
            target_road = "DH-01->CHC-01"
        elif "chc-3" in ql or "trimbak" in ql:
            target_road = "DH-01->CHC-03"
        elif "phc-3" in ql or "peint" in ql:
            target_road = "CHC-03->PHC-03"

        stressed_params = base_params.model_copy(update={"closed_road": target_road})
        stressed_state = compute_platform_state(stressed_params)

        tool_res = {
            "simulated_closed_road": target_road,
            "baseline_transfers": len(state["transfer_proposals"]),
            "rerouted_transfers": len(stressed_state["transfer_proposals"]),
            "baseline_stockout_days": state["counterfactual"].mediflow_stockout_days,
            "rerouted_stockout_days": stressed_state["counterfactual"].mediflow_stockout_days,
            "sample_rerouted": [
                {
                    "id": t.id,
                    "route": f"{t.from_facility_id} -> {t.to_facility_id}",
                    "medicine": t.medicine_name,
                    "qty": t.quantity,
                    "distance_km": t.distance_km,
                    "eta_hours": t.eta_hours,
                }
                for t in stressed_state["transfer_proposals"][:4]
            ],
        }
        tool_calls.append(
            CopilotToolCall(
                tool_name="simulate_road_closure_reoptimize",
                arguments={"closed_road": target_road, "scenario": req.scenario},
                result_summary=tool_res,
            )
        )
        calc_steps.append(f"1. Re-ran Dijkstra open-road graph & OR-Tools MILP with closed_road='{target_road}'.")
        calc_steps.append(
            f"2. MILP found {len(stressed_state['transfer_proposals'])} valid rerouted transfers "
            f"(30d residual stockout-days: {stressed_state['counterfactual'].mediflow_stockout_days} vs "
            f"baseline {state['counterfactual'].mediflow_stockout_days})."
        )
        route_lines = "; ".join(
            f"{r['route']} ({r['medicine']}: {r['qty']}u, {r['distance_km']}km, ETA {r['eta_hours']}h)"
            for r in tool_res["sample_rerouted"]
        )
        det_answer = (
            f"Simulating closure of `{target_road}`: OR-Tools re-optimizes lateral corridors and produces "
            f"**{len(stressed_state['transfer_proposals'])} feasible transfers** "
            f"(30-day residual stockout-days: **{stressed_state['counterfactual'].mediflow_stockout_days}** vs "
            f"**{state['counterfactual'].mediflow_stockout_days}** baseline). Key rerouted transfers: {route_lines or 'none required'}. "
            f"*Proposal subject to DMHO approval.*"
        )

    # Case 2: Simulate specific transfer if numbers + facilities mentioned
    elif "simulate" in ql and ("transfer" in ql or "send" in ql or "move" in ql):
        med_id = _match_medicine(state, q) or "MED-01"
        qty_m = re.search(r"\b(\d{1,4})\s*(?:units|u|packs|vials)?\b", ql)
        qty = int(qty_m.group(1)) if qty_m else 25
        # Find two facilities in query
        found_facs = [f.id for f in state["facilities"] if f.id.lower() in ql or (f.brief_alias and f.brief_alias.lower() in ql)]
        src = found_facs[0] if len(found_facs) >= 2 else "CHC-02"
        dst = found_facs[1] if len(found_facs) >= 2 else (found_facs[0] if found_facs else "CHC-01")
        if src == dst:
            src = "DH-01"
        res = tool_simulate_transfer(state, src, dst, med_id, qty)
        tool_calls.append(
            CopilotToolCall(
                tool_name="simulate_transfer",
                arguments={"from": src, "to": dst, "medicine_id": med_id, "quantity": qty},
                result_summary=res,
            )
        )
        calc_steps.append(f"1. Checked shortest cold-chain-valid path {src} -> {dst} and donor safety floor ({DONOR_SAFETY_DAYS}d).")
        calc_steps.append(f"2. Result: feasible={res.get('feasible')}, reason={res.get('reason')}")
        if res.get("feasible"):
            det_answer = (
                f"Transferring **{qty} units of {res['medicine']}** from **{res['from']}** to **{res['to']}** is **feasible** "
                f"({res['distance_km']} km, ETA {res['eta_hours']}h). Recipient cover increases from "
                f"**{res['recipient_before_days_supply']}d** to **{res['recipient_after_days_supply']}d**, while donor retains "
                f"**{res['donor_post_days_supply']}d** (>= {DONOR_SAFETY_DAYS:.0f}d safety floor)."
            )
        else:
            det_answer = f"Proposed transfer is **not feasible**: {res.get('reason')}"

    # Case 3: Find donors
    elif "donor" in ql or "who can supply" in ql or "where can we get" in ql:
        med_id = _match_medicine(state, q) or "MED-01"
        fac_id = _match_facility(state, q)
        res = tool_find_donors(state, med_id, fac_id)
        tool_calls.append(
            CopilotToolCall(
                tool_name="find_donors",
                arguments={"medicine_id": med_id, "target_facility_id": fac_id},
                result_summary=res,
            )
        )
        donors = res.get("donors", [])
        calc_steps.append(f"1. Scanned all 10 facilities for {res.get('medicine')} exceeding {DONOR_SAFETY_DAYS:.0f}d safety stock.")
        calc_steps.append(f"2. Found {len(donors)} eligible donors; verified open-road & cold-chain={res.get('cold_chain')} reachability.")
        if donors:
            top_str = ", ".join(
                f"**{d['donor_name']}** ({d['donatable_excess']}u excess, {d['days_of_supply']}d cover"
                + (f", {d['distance_km']}km / {d['eta_hours']}h" if d["distance_km"] else "")
                + ")"
                for d in donors[:3]
            )
            det_answer = f"Top eligible donors for **{res['medicine']}**: {top_str}. *Proposals require officer approval.*"
        else:
            det_answer = f"No facility currently holds excess {res.get('medicine')} above the {DONOR_SAFETY_DAYS:.0f}-day safety stock floor. Trigger procurement."

    # Case 4: Explain alert
    elif "explain" in ql or "why" in ql:
        med_id = _match_medicine(state, q)
        fac_id = _match_facility(state, q)
        res = tool_explain_alert(state, fac_id, med_id)
        tool_calls.append(
            CopilotToolCall(
                tool_name="explain_alert",
                arguments={"facility_id": fac_id, "medicine_id": med_id},
                result_summary=res,
            )
        )
        calc_steps.append(f"1. Retrieved highest-priority matching risk alert & OR-Tools transfer plan.")
        if res.get("found"):
            exp = res["explanation"]
            calc_steps.append(f"2. Grounded metrics: {res['days_of_supply']}d supply, {res['prob_stockout_14d']*100:.0f}% 14d risk.")
            det_answer = (
                f"**{res['facility']} — {res['medicine']}**: {exp['why_shortage_occurs']} "
                f"**Recommended action:** {exp['recommended_action']} "
                f"**Risk if no action:** {exp['risk_if_no_action']}"
            )
        else:
            det_answer = "No active shortage alert matches that facility/medicine filter."

    # Default Case 5: Forecast / Stockout query (e.g., "Which PHCs will run out of ORS before Friday?")
    else:
        med_id = _match_medicine(state, q)
        fac_id = _match_facility(state, q)
        fac_type = "PHC" if "phc" in ql else ("CHC" if "chc" in ql else None)
        max_days = 5.0 if ("friday" in ql or "week" in ql or "5 day" in ql) else 10.0
        res = tool_get_forecast(state, med_id, fac_id, fac_type, max_days=max_days)
        tool_calls.append(
            CopilotToolCall(
                tool_name="get_forecast",
                arguments={
                    "medicine_id": med_id,
                    "facility_id": fac_id,
                    "facility_type": fac_type,
                    "max_days": max_days,
                },
                result_summary=res,
            )
        )
        items = res["forecasts"]
        urgent = [i for i in items if i["days_of_supply"] <= max_days]
        calc_steps.append(
            f"1. Queried Holt-Winters probabilistic forecasts (filter: type={fac_type or 'ALL'}, med={med_id or 'ALL'}, horizon<={max_days:.0f}d)."
        )
        calc_steps.append(f"2. Identified {len(urgent)} facility-medicine pairs crossing zero usable stock within {max_days:.0f} days.")
        if urgent:
            bullets = "; ".join(
                f"**{u['facility_name']}** ({u['medicine_name']}: **{u['usable_stock']}u**, **{u['days_of_supply']}d** cover, "
                f"runs out **{u['expected_stockout_date']}**, {u['prob_stockout_7d']*100:.0f}% 7d risk)"
                for u in urgent[:4]
            )
            # Also auto-check donors for the top urgent item!
            donors_res = tool_find_donors(state, urgent[0]["medicine_id"], urgent[0]["facility_id"])
            tool_calls.append(
                CopilotToolCall(
                    tool_name="find_donors",
                    arguments={"medicine_id": urgent[0]["medicine_id"], "target_facility_id": urgent[0]["facility_id"]},
                    result_summary=donors_res,
                )
            )
            top_donor = donors_res["donors"][0]["donor_name"] if donors_res.get("donors") else "central procurement"
            det_answer = (
                f"**{len(urgent)}** critical shortage(s) within {max_days:.0f} days: {bullets}. "
                f"Top candidate donor for {urgent[0]['medicine_name']}: **{top_donor}**."
            )
        elif items:
            top = items[0]
            det_answer = (
                f"No facilities matching your filter are projected to hit zero stock within {max_days:.0f} days. "
                f"Lowest buffer is **{top['facility_name']}** ({top['medicine_name']}: {top['usable_stock']}u, {top['days_of_supply']}d cover)."
            )
        else:
            det_answer = "No matching facility-medicine forecast records found."

    gemini_answer = _try_gemini_synthesis(q, tool_calls)
    if gemini_answer:
        return CopilotResponse(
            answer=gemini_answer,
            grounded_by="gemini",
            tool_calls=tool_calls,
            calculation_steps=calc_steps,
        )

    return CopilotResponse(
        answer=det_answer,
        grounded_by="deterministic_tool_engine",
        tool_calls=tool_calls,
        calculation_steps=calc_steps,
    )
