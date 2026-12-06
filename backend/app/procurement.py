"""Procurement planning with service-level z-score safety stock, lead-time variability, and budget cap."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import timedelta
from typing import Dict, List, Tuple

from .config import (
    REFERENCE_DATE,
    VEN_SERVICE_LEVELS,
    VEN_WEIGHTS,
)
from .schemas import (
    Facility,
    Medicine,
    ProcurementItem,
    StockoutRiskItem,
    TransferProposal,
)


def compute_procurement_plan(
    facilities: List[Facility],
    medicines: List[Medicine],
    risks: List[StockoutRiskItem],
    transfers: List[TransferProposal],
    supplier_delay_days: int = 0,
    budget_cap_inr: float = 650_000.0,
) -> List[ProcurementItem]:
    """
    Compute Reorder Point (ROP), Safety Stock (with lead-time & demand variability),
    recommended order quantity (30d cycle target), budget-capped allocation prioritized by
    VEN + equity score, order-by date, and lead-time transfer bridge flag.
    """
    fac_map = {f.id: f for f in facilities}
    med_map = {m.id: m for m in medicines}

    inbound_map: Dict[Tuple[str, str], int] = defaultdict(int)
    for t in transfers:
        inbound_map[(t.to_facility_id, t.medicine_id)] += t.quantity

    candidates: List[ProcurementItem] = []

    for r in risks:
        med = med_map[r.medicine_id]
        fac = fac_map[r.facility_id]
        eff_lead = med.lead_time_days + max(0, supplier_delay_days)
        lead_std = max(0.8, 0.22 * eff_lead)

        sl_info = VEN_SERVICE_LEVELS[med.ven]
        z = sl_info["z_score"]
        sl_pct = round(sl_info["service_level"] * 100.0, 1)

        # Safety stock formula: z * sqrt(L * sigma_d^2 + d_bar^2 * sigma_L^2)
        ss = int(
            math.ceil(
                z * math.sqrt(eff_lead * (r.demand_std ** 2) + (r.avg_daily_demand ** 2) * (lead_std ** 2))
            )
        )
        rop = int(math.ceil(r.avg_daily_demand * eff_lead + ss))

        inbound_qty = inbound_map.get((r.facility_id, r.medicine_id), 0)
        effective_stock = r.current_usable_stock + inbound_qty

        # Order if effective stock (or current stock for urgent items) is below ROP or < 21d supply
        target_cycle_stock = int(math.ceil(r.avg_daily_demand * (eff_lead + 25.0) + ss))
        if effective_stock > rop and r.days_of_supply >= 14.0:
            continue

        order_qty = max(10, target_cycle_stock - effective_stock)
        # Order-by date: when stock hits ROP (today if already <= ROP)
        days_until_rop = max(0.0, (r.current_usable_stock - rop) / max(0.2, r.avg_daily_demand))
        order_by_date = (REFERENCE_DATE + timedelta(days=int(round(days_until_rop)))).isoformat()

        # Bridge flag: current stock runs out before supplier delivery can arrive
        bridge_needed = r.days_of_supply < eff_lead
        bridge_gap = round(max(0.0, eff_lead - r.days_of_supply), 1)

        priority_score = round(
            VEN_WEIGHTS[med.ven] * fac.equity_weight * (1.5 if bridge_needed else 1.0) * (0.5 + r.prob_stockout_14d),
            2,
        )

        candidates.append(
            ProcurementItem(
                id=f"PO-{r.facility_id}-{r.medicine_id}",
                facility_id=r.facility_id,
                facility_name=fac.name,
                medicine_id=r.medicine_id,
                medicine_name=med.name,
                ven=med.ven,
                current_usable_stock=r.current_usable_stock,
                avg_daily_demand=r.avg_daily_demand,
                lead_time_days=eff_lead,
                service_level_pct=sl_pct,
                z_score=z,
                safety_stock=ss,
                reorder_point=rop,
                recommended_order_qty=order_qty,
                budget_allocated_qty=order_qty,
                estimated_cost_inr=round(order_qty * med.unit_cost_inr, 2),
                order_by_date=order_by_date,
                transfer_bridge_needed=bridge_needed,
                bridge_gap_days=bridge_gap,
                priority_score=priority_score,
                explanation={},
            )
        )

    # Sort by Equity & VEN priority descending and allocate under budget cap
    candidates.sort(key=lambda c: (-c.priority_score, -c.bridge_gap_days))

    remaining_budget = max(0.0, float(budget_cap_inr))
    for item in candidates:
        unit_cost = med_map[item.medicine_id].unit_cost_inr
        full_cost = item.recommended_order_qty * unit_cost
        if full_cost <= remaining_budget:
            item.budget_allocated_qty = item.recommended_order_qty
            item.estimated_cost_inr = round(full_cost, 2)
            remaining_budget -= full_cost
        elif remaining_budget >= unit_cost * 5:
            affordable_qty = int(remaining_budget // unit_cost)
            item.budget_allocated_qty = affordable_qty
            item.estimated_cost_inr = round(affordable_qty * unit_cost, 2)
            remaining_budget -= affordable_qty * unit_cost
        else:
            item.budget_allocated_qty = 0
            item.estimated_cost_inr = 0.0

    # Keep top 35 actionable procurement items for clarity
    return candidates[:35]
