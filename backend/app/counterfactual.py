"""30-Day Counterfactual Simulator: Reactive (Do Nothing) vs MediFlow Proactive Plan."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import timedelta
from typing import Dict, List, Tuple

from .config import REFERENCE_DATE
from .schemas import (
    BatchRecord,
    CounterfactualDayPoint,
    CounterfactualSummary,
    Medicine,
    ProcurementItem,
    StockoutRiskItem,
    TransferProposal,
)


def run_counterfactual_simulation(
    clean_batches: List[BatchRecord],
    risks: List[StockoutRiskItem],
    transfers: List[TransferProposal],
    procurement: List[ProcurementItem],
    medicines: List[Medicine],
    horizon_days: int = 30,
) -> CounterfactualSummary:
    """
    Simulate 30 days side-by-side:
      - Reactive (do nothing): no transfers, non-FEFO picking, reactive reorders only after stock hits zero.
      - MediFlow Plan: OR-Tools transfers + strict FEFO batch draw + proactive ROP procurement arrivals.
    """
    med_map = {m.id: m for m in medicines}
    risk_map: Dict[Tuple[str, str], StockoutRiskItem] = {
        (r.facility_id, r.medicine_id): r for r in risks
    }

    # Build initial batch states: [expiry_day, qty]
    reactive_batches: Dict[Tuple[str, str], List[List[float]]] = defaultdict(list)
    mediflow_batches: Dict[Tuple[str, str], List[List[float]]] = defaultdict(list)
    batch_lookup: Dict[str, List[float]] = {}

    for b in clean_batches:
        if b.quarantined or b.quantity <= 0 or b.days_to_expiry <= 0:
            continue
        k = (b.facility_id, b.medicine_id)
        reactive_batches[k].append([float(b.days_to_expiry), float(b.quantity)])
        mf_entry = [float(b.days_to_expiry), float(b.quantity)]
        mediflow_batches[k].append(mf_entry)
        batch_lookup[b.batch_id] = mf_entry

    # Reactive picks newest boxes first (LIFO / no FEFO discipline); MediFlow picks earliest-expiring first (FEFO)
    for k in reactive_batches:
        reactive_batches[k].sort(key=lambda x: -x[0])
        mediflow_batches[k].sort(key=lambda x: x[0])

    # Apply MediFlow transfers (deduct at day 0 from donor batch, arrive at arrival_day at dest)
    transfer_arrivals: Dict[int, List[Tuple[str, str, int, float]]] = defaultdict(list)
    for t in transfers:
        if t.status == "rejected":
            continue
        qty = t.approved_quantity if t.approved_quantity is not None else t.quantity
        if qty <= 0:
            continue
        src_entry = batch_lookup.get(t.batch_id)
        if src_entry and src_entry[1] > 0:
            moved = min(float(qty), src_entry[1])
            src_entry[1] -= moved
            arr_day = max(1, int(math.ceil(t.eta_hours / 24.0)))
            transfer_arrivals[arr_day].append((t.to_facility_id, t.medicine_id, int(t.batch_days_to_expiry), moved))

    # Schedule proactive procurement arrivals
    proactive_arrivals: Dict[int, List[Tuple[str, str, int, float]]] = defaultdict(list)
    scheduled_mf_keys = set()
    for po in procurement:
        if po.status == "rejected" or po.budget_allocated_qty <= 0:
            continue
        arr_day = max(2, min(horizon_days, po.lead_time_days))
        med = med_map[po.medicine_id]
        proactive_arrivals[arr_day].append(
            (po.facility_id, po.medicine_id, med.shelf_life_days, float(po.budget_allocated_qty))
        )
        scheduled_mf_keys.add((po.facility_id, po.medicine_id))

    reactive_pending_order_day: Dict[Tuple[str, str], int] = {}
    mediflow_pending_order_day: Dict[Tuple[str, str], int] = {}

    reactive_stockout_days = 0
    mediflow_stockout_days = 0
    reactive_unmet_units_total = 0.0
    mediflow_unmet_units_total = 0.0
    total_demand_units = 0.0
    reactive_patients_risk = 0.0
    mediflow_patients_risk = 0.0
    reactive_waste_inr = 0.0
    mediflow_waste_inr = 0.0

    daily_series: List[CounterfactualDayPoint] = []

    for day in range(1, horizon_days + 1):
        # MediFlow arrivals (transfers & proactive POs)
        for fac_id, med_id, dte, qty in transfer_arrivals.get(day, []):
            mediflow_batches[(fac_id, med_id)].append([float(dte), float(qty)])
            mediflow_batches[(fac_id, med_id)].sort(key=lambda x: x[0])

        for fac_id, med_id, dte, qty in proactive_arrivals.get(day, []):
            mediflow_batches[(fac_id, med_id)].append([float(dte + day), float(qty)])
            mediflow_batches[(fac_id, med_id)].sort(key=lambda x: x[0])

        day_r_stockouts = 0
        day_m_stockouts = 0
        day_demand_sum = 0.0
        day_r_unmet = 0.0
        day_m_unmet = 0.0

        for (fac_id, med_id), r in risk_map.items():
            med = med_map[med_id]
            d = r.forecast_series[day - 1].predicted if day <= len(r.forecast_series) else r.avg_daily_demand
            day_demand_sum += d
            total_demand_units += d

            # Reactive arrival (only ordered after stockout)
            if reactive_pending_order_day.get((fac_id, med_id)) == day:
                reactive_batches[(fac_id, med_id)].append([float(med.shelf_life_days + day), float(max(15.0, d * 22.0))])
                reactive_batches[(fac_id, med_id)].sort(key=lambda x: -x[0])

            # MediFlow routine ROP arrival for healthy items/donors that dip below ROP mid-month
            if mediflow_pending_order_day.get((fac_id, med_id)) == day:
                mediflow_batches[(fac_id, med_id)].append([float(med.shelf_life_days + day), float(max(15.0, d * 22.0))])
                mediflow_batches[(fac_id, med_id)].sort(key=lambda x: x[0])

            # 1. Reactive drawdown (non-FEFO)
            r_need = d
            for entry in reactive_batches.get((fac_id, med_id), []):
                if entry[0] < day or entry[1] <= 0:
                    continue
                take = min(entry[1], r_need)
                entry[1] -= take
                r_need -= take
                if r_need <= 1e-6:
                    break

            if r_need > 0.25:
                day_r_stockouts += 1
                reactive_stockout_days += 1
                day_r_unmet += r_need
                reactive_unmet_units_total += r_need
                reactive_patients_risk += r_need * med.patients_per_unit
                if (fac_id, med_id) not in reactive_pending_order_day:
                    reactive_pending_order_day[(fac_id, med_id)] = day + med.lead_time_days + 3

            # 2. MediFlow drawdown (strict FEFO + proactive ROP check)
            m_need = d
            for entry in mediflow_batches.get((fac_id, med_id), []):
                if entry[0] < day or entry[1] <= 0:
                    continue
                take = min(entry[1], m_need)
                entry[1] -= take
                m_need -= take
                if m_need <= 1e-6:
                    break

            # Trigger routine ROP replenishment if remaining stock drops below lead_time + 5d cover
            m_rem = sum(e[1] for e in mediflow_batches.get((fac_id, med_id), []) if e[0] >= day and e[1] > 0)
            if (
                (fac_id, med_id) not in scheduled_mf_keys
                and (fac_id, med_id) not in mediflow_pending_order_day
                and m_rem < d * (med.lead_time_days + 5.0)
            ):
                mediflow_pending_order_day[(fac_id, med_id)] = day + med.lead_time_days

            if m_need > 0.25:
                day_m_stockouts += 1
                mediflow_stockout_days += 1
                day_m_unmet += m_need
                mediflow_unmet_units_total += m_need
                mediflow_patients_risk += m_need * med.patients_per_unit

            # Expire batches whose expiry day == day
            for entry in reactive_batches.get((fac_id, med_id), []):
                if int(round(entry[0])) == day and entry[1] > 0:
                    reactive_waste_inr += entry[1] * med.unit_cost_inr
                    entry[1] = 0.0

            for entry in mediflow_batches.get((fac_id, med_id), []):
                if int(round(entry[0])) == day and entry[1] > 0:
                    mediflow_waste_inr += entry[1] * med.unit_cost_inr
                    entry[1] = 0.0

        r_sl = round(max(0.0, (1.0 - day_r_unmet / max(1.0, day_demand_sum)) * 100.0), 1)
        m_sl = round(max(0.0, (1.0 - day_m_unmet / max(1.0, day_demand_sum)) * 100.0), 1)

        daily_series.append(
            CounterfactualDayPoint(
                day=day,
                date=(REFERENCE_DATE + timedelta(days=day)).isoformat(),
                reactive_stockouts=day_r_stockouts,
                mediflow_stockouts=day_m_stockouts,
                reactive_service_level=r_sl,
                mediflow_service_level=m_sl,
                reactive_cumulative_waste_inr=round(reactive_waste_inr, 0),
                mediflow_cumulative_waste_inr=round(mediflow_waste_inr, 0),
            )
        )

    r_sl_total = round(max(0.0, (1.0 - reactive_unmet_units_total / max(1.0, total_demand_units)) * 100.0), 1)
    m_sl_total = round(max(0.0, (1.0 - mediflow_unmet_units_total / max(1.0, total_demand_units)) * 100.0), 1)

    return CounterfactualSummary(
        horizon_days=horizon_days,
        reactive_stockout_days=reactive_stockout_days,
        mediflow_stockout_days=mediflow_stockout_days,
        stockout_days_avoided=max(0, reactive_stockout_days - mediflow_stockout_days),
        reactive_patients_at_risk=int(round(reactive_patients_risk)),
        mediflow_patients_at_risk=int(round(mediflow_patients_risk)),
        patients_at_risk_avoided=max(0, int(round(reactive_patients_risk - mediflow_patients_risk))),
        reactive_expiry_waste_inr=round(reactive_waste_inr, 2),
        mediflow_expiry_waste_inr=round(mediflow_waste_inr, 2),
        expiry_waste_saved_inr=round(max(0.0, reactive_waste_inr - mediflow_waste_inr), 2),
        reactive_service_level_pct=r_sl_total,
        mediflow_service_level_pct=m_sl_total,
        service_level_improvement_pct=round(max(0.0, m_sl_total - r_sl_total), 1),
        daily_series=daily_series,
    )
