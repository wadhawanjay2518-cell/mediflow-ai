"""Batch-level FEFO (First-Expired, First-Out) expiry waste simulation."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Tuple

from .config import MIN_EXPIRY_AFTER_ARRIVAL_DAYS, NEAR_EXPIRY_WINDOW_DAYS
from .schemas import (
    BatchRecord,
    ExpiryBatchRisk,
    Facility,
    Medicine,
    StockoutRiskItem,
)


def simulate_fefo_expiry(
    clean_batches: List[BatchRecord],
    risks: List[StockoutRiskItem],
    facilities: List[Facility],
    medicines: List[Medicine],
) -> List[ExpiryBatchRisk]:
    """
    Run day-by-day FEFO consumption simulation across all clean batches.
    Returns ExpiryBatchRisk items sorted by expiry risk & wasted INR value.
    """
    fac_map = {f.id: f for f in facilities}
    med_map = {m.id: m for m in medicines}
    risk_map: Dict[Tuple[str, str], StockoutRiskItem] = {
        (r.facility_id, r.medicine_id): r for r in risks
    }

    # Identify medicines that have at least one needy facility (< 12d supply) for Transfer recommendations
    needy_meds: Dict[str, List[StockoutRiskItem]] = defaultdict(list)
    for r in risks:
        if r.days_of_supply < 12.0:
            needy_meds[r.medicine_id].append(r)

    grouped: Dict[Tuple[str, str], List[BatchRecord]] = defaultdict(list)
    for b in clean_batches:
        if not b.quarantined and b.quantity > 0:
            grouped[(b.facility_id, b.medicine_id)].append(b)

    results: List[ExpiryBatchRisk] = []

    for (fac_id, med_id), batch_list in grouped.items():
        sorted_batches = sorted(batch_list, key=lambda x: x.days_to_expiry)
        risk_item = risk_map.get((fac_id, med_id))
        avg_d = risk_item.avg_daily_demand if risk_item else 2.0
        series = risk_item.forecast_series if risk_item else []

        remaining = {b.batch_id: float(b.quantity) for b in sorted_batches}
        consumed_before_exp = {b.batch_id: 0.0 for b in sorted_batches}
        max_horizon = min(120, max(b.days_to_expiry for b in sorted_batches))

        for day in range(1, max_horizon + 1):
            day_demand = series[day - 1].predicted if day <= len(series) else avg_d
            demand_left = float(day_demand)
            for b in sorted_batches:
                if b.days_to_expiry < day:
                    continue
                avail = remaining[b.batch_id]
                if avail <= 0:
                    continue
                used = min(avail, demand_left)
                remaining[b.batch_id] -= used
                consumed_before_exp[b.batch_id] += used
                demand_left -= used
                if demand_left <= 1e-6:
                    break

        fac = fac_map[fac_id]
        med = med_map[med_id]

        for b in sorted_batches:
            # If batch expires beyond simulation horizon (120d), estimate linear drain
            if b.days_to_expiry > max_horizon:
                extra_days = b.days_to_expiry - max_horizon
                extra_use = min(remaining[b.batch_id], extra_days * avg_d)
                consumed_before_exp[b.batch_id] += extra_use
                remaining[b.batch_id] -= extra_use

            wasted = int(round(max(0.0, remaining[b.batch_id])))
            consumed = max(0, b.quantity - wasted)
            wasted_val = round(wasted * b.unit_cost_inr, 2)

            waste_ratio = wasted / max(1, b.quantity)
            urgency_factor = max(0.0, (45.0 - min(45, b.days_to_expiry)) / 45.0)
            if wasted > 0:
                score = round(min(100.0, 35.0 + 45.0 * waste_ratio + 20.0 * urgency_factor), 1)
            elif b.days_to_expiry <= NEAR_EXPIRY_WINDOW_DAYS:
                score = round(min(45.0, 15.0 + 30.0 * urgency_factor), 1)
            else:
                score = round(5.0 * urgency_factor, 1)

            # Determine action recommendation
            has_needy_peer = any(
                peer.facility_id != fac_id
                and (not med.cold_chain or fac_map[peer.facility_id].cold_chain_capable)
                for peer in needy_meds.get(med_id, [])
            )

            if wasted == 0 and b.days_to_expiry > NEAR_EXPIRY_WINDOW_DAYS:
                action = "Healthy"
                expl = f"FEFO absorbs all {b.quantity} units over {b.days_to_expiry} days at ~{avg_d:.1f}/day."
            elif wasted > 0 and has_needy_peer and b.days_to_expiry > MIN_EXPIRY_AFTER_ARRIVAL_DAYS + 1:
                action = "Transfer"
                expl = (
                    f"Only {consumed}/{b.quantity} units consumed locally before expiry in {b.days_to_expiry}d "
                    f"(~{avg_d:.1f}/day); {wasted} units (₹{wasted_val:,.0f}) will waste unless transferred to high-demand facilities."
                )
            elif wasted > 0 and b.days_to_expiry <= 25:
                action = "Return to Supplier"
                expl = (
                    f"{wasted} units (₹{wasted_val:,.0f}) cannot be absorbed locally or via eligible transfer before expiry "
                    f"in {b.days_to_expiry}d; initiate supplier credit return."
                )
            elif wasted > 0:
                action = "Prioritise Dispensing"
                expl = (
                    f"Batch expires in {b.days_to_expiry}d with {wasted} excess units (₹{wasted_val:,.0f}) projected; "
                    f"enforce strict FEFO counter rotation."
                )
            else:
                action = "Prioritise Dispensing"
                expl = (
                    f"Near-expiry window ({b.days_to_expiry}d left), but local demand ({avg_d:.1f}/day) consumes all "
                    f"{b.quantity} units if FEFO priority is enforced."
                )

            results.append(
                ExpiryBatchRisk(
                    batch_id=b.batch_id,
                    facility_id=fac_id,
                    facility_name=fac.name,
                    medicine_id=med_id,
                    medicine_name=med.name,
                    ven=med.ven,
                    quantity=b.quantity,
                    expiry_date=b.expiry_date,
                    days_to_expiry=b.days_to_expiry,
                    fefo_consumed_before_expiry=consumed,
                    projected_wasted_units=wasted,
                    projected_wasted_value_inr=wasted_val,
                    expiry_risk_score=score,
                    recommended_action=action,
                    explanation=expl,
                )
            )

    results.sort(key=lambda r: (-r.projected_wasted_value_inr, -r.expiry_risk_score, r.days_to_expiry))
    return results
