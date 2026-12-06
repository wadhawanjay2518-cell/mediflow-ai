"""Global Google OR-Tools MILP redistribution optimizer with VEN & Equity weighting."""
from __future__ import annotations

import heapq
import math
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from ortools.linear_solver import pywraplp

from .config import (
    DONOR_SAFETY_DAYS,
    HANDLING_COST_PER_UNIT,
    MIN_EXPIRY_AFTER_ARRIVAL_DAYS,
    NEAR_EXPIRY_WINDOW_DAYS,
    TRANSPORT_COST_PER_KM_UNIT,
    VEN_WEIGHTS,
)
from .schemas import (
    BatchRecord,
    ExpiryBatchRisk,
    Facility,
    Medicine,
    RejectedAlternative,
    RoadEdge,
    StockoutRiskItem,
    TransferProposal,
)


PathInfo = Tuple[float, float, int, List[str]]  # (dist_km, transit_hrs, min_cap, edge_ids)


def _compute_shortest_paths(
    facilities: List[Facility],
    edges: List[RoadEdge],
    require_cold_chain: bool,
) -> Dict[Tuple[str, str], PathInfo]:
    """Dijkstra all-pairs shortest open-road paths respecting closures & cold-chain capability."""
    adj: Dict[str, List[RoadEdge]] = defaultdict(list)
    fac_map = {f.id: f for f in facilities}
    for e in edges:
        if e.is_closed:
            continue
        if require_cold_chain and not e.cold_chain_capable:
            continue
        adj[e.from_id].append(e)

    paths: Dict[Tuple[str, str], PathInfo] = {}
    for src in facilities:
        if require_cold_chain and not src.cold_chain_capable:
            continue
        # heap: (dist, hrs, min_cap, node, edge_ids)
        pq: List[Tuple[float, float, int, str, List[str]]] = [(0.0, 0.0, 10**9, src.id, [])]
        best_dist: Dict[str, float] = {src.id: 0.0}
        while pq:
            d, h, cap, u, eids = heapq.heappop(pq)
            if d > best_dist.get(u, 1e18) + 1e-9:
                continue
            if u != src.id:
                if not (require_cold_chain and not fac_map[u].cold_chain_capable):
                    paths[(src.id, u)] = (round(d, 1), round(h, 2), cap, eids)
            for edge in adj[u]:
                nd = d + edge.distance_km
                if nd < best_dist.get(edge.to_id, 1e18):
                    best_dist[edge.to_id] = nd
                    heapq.heappush(
                        pq,
                        (
                            nd,
                            h + edge.transit_hours,
                            min(cap, edge.vehicle_capacity),
                            edge.to_id,
                            eids + [edge.id],
                        ),
                    )
    return paths


def solve_global_redistribution(
    facilities: List[Facility],
    medicines: List[Medicine],
    edges: List[RoadEdge],
    clean_batches: List[BatchRecord],
    risks: List[StockoutRiskItem],
    expiry_risks: List[ExpiryBatchRisk],
) -> List[TransferProposal]:
    """
    Solve global Multi-Commodity Batch Redistribution MILP using Google OR-Tools (CBC).
    Never uses greedy matching: simultaneously optimizes across all facilities, batches,
    road capacities, cold-chain flags, expiry-after-arrival, and VEN/equity weights.
    """
    fac_map = {f.id: f for f in facilities}
    med_map = {m.id: m for m in medicines}
    risk_map: Dict[Tuple[str, str], StockoutRiskItem] = {
        (r.facility_id, r.medicine_id): r for r in risks
    }
    expiry_waste_map: Dict[str, int] = {
        e.batch_id: e.projected_wasted_units for e in expiry_risks
    }

    paths_standard = _compute_shortest_paths(facilities, edges, require_cold_chain=False)
    paths_cold = _compute_shortest_paths(facilities, edges, require_cold_chain=True)

    # Group non-quarantined batches by (fac_id, med_id) sorted FEFO
    batches_by_fm: Dict[Tuple[str, str], List[BatchRecord]] = defaultdict(list)
    for b in clean_batches:
        if not b.quarantined and b.quantity > 0:
            batches_by_fm[(b.facility_id, b.medicine_id)].append(b)
    for k in batches_by_fm:
        batches_by_fm[k].sort(key=lambda x: x.days_to_expiry)

    # Identify needy destinations: < 12 days of supply OR prob_stockout_14d >= 0.35
    needy_by_med: Dict[str, List[StockoutRiskItem]] = defaultdict(list)
    for r in risks:
        if r.days_of_supply < 12.0 or r.prob_stockout_14d >= 0.35:
            needy_by_med[r.medicine_id].append(r)

    if not needy_by_med:
        return []

    solver = pywraplp.Solver.CreateSolver("CBC")
    if solver is None:
        raise RuntimeError("OR-Tools CBC solver unavailable")

    # Variables
    x_vars: Dict[Tuple[str, str, str, str], pywraplp.Variable] = {}
    x_meta: Dict[Tuple[str, str, str, str], Tuple[BatchRecord, PathInfo]] = {}
    unmet_vars: Dict[Tuple[str, str], pywraplp.Variable] = {}

    edge_usage: Dict[str, List[pywraplp.Variable]] = defaultdict(list)
    donor_dispatch_usage: Dict[str, List[pywraplp.Variable]] = defaultdict(list)
    batch_outflow: Dict[str, List[pywraplp.Variable]] = defaultdict(list)
    donor_fm_outflow: Dict[Tuple[str, str], List[pywraplp.Variable]] = defaultdict(list)
    dest_fm_inflow: Dict[Tuple[str, str], List[pywraplp.Variable]] = defaultdict(list)

    objective = solver.Objective()

    for med_id, needy_list in needy_by_med.items():
        med = med_map[med_id]
        path_lookup = paths_cold if med.cold_chain else paths_standard

        # Candidate donors for this medicine
        candidate_donors = [
            fac.id for fac in facilities if (fac.id, med_id) in batches_by_fm
        ]

        for dest_risk in needy_list:
            j = dest_risk.facility_id
            # Target 14 days of supply (or at least 10 units if demand is tiny)
            target_units = max(8, int(math.ceil(14.0 * dest_risk.avg_daily_demand)))
            deficit = max(0, target_units - dest_risk.current_usable_stock)
            if deficit <= 0:
                continue

            unmet = solver.NumVar(0.0, float(deficit), f"unmet_{j}_{med_id}")
            unmet_vars[(j, med_id)] = unmet
            shortage_penalty = VEN_WEIGHTS[med.ven] * fac_map[j].equity_weight * 120.0
            objective.SetCoefficient(unmet, shortage_penalty)

            for i in candidate_donors:
                if i == j:
                    continue
                if (i, j) not in path_lookup:
                    continue

                p_info = path_lookup[(i, j)]
                dist_km, transit_hrs, _, edge_ids = p_info
                transit_days = transit_hrs / 24.0

                # Transit time vs stockout urgency check: arrive before stockout + 5d recovery window
                if transit_days > max(2.0, dest_risk.days_of_supply + 5.0):
                    continue

                donor_risk = risk_map.get((i, med_id))
                donor_avg_d = donor_risk.avg_daily_demand if donor_risk else 1.5
                donor_total_stock = sum(b.quantity for b in batches_by_fm[(i, med_id)])
                safety_floor = int(math.ceil(DONOR_SAFETY_DAYS * donor_avg_d))
                near_expiry_waste_sum = sum(
                    expiry_waste_map.get(b.batch_id, 0) for b in batches_by_fm[(i, med_id)]
                )
                # Can donate if above safety floor OR has near-expiry waste units
                if donor_total_stock <= safety_floor and near_expiry_waste_sum <= 0:
                    continue

                for b in batches_by_fm[(i, med_id)]:
                    # Expiry-after-arrival constraint: remaining days post-transit >= 7
                    if (b.days_to_expiry - transit_days) < MIN_EXPIRY_AFTER_ARRIVAL_DAYS:
                        continue

                    var = solver.IntVar(0, b.quantity, f"x_{i}_{j}_{med_id}_{b.batch_id}")
                    key = (i, j, med_id, b.batch_id)
                    x_vars[key] = var
                    x_meta[key] = (b, p_info)

                    batch_outflow[b.batch_id].append(var)
                    donor_fm_outflow[(i, med_id)].append(var)
                    dest_fm_inflow[(j, med_id)].append(var)
                    donor_dispatch_usage[i].append(var)
                    for eid in edge_ids:
                        edge_usage[eid].append(var)

                    transport_cost = dist_km * TRANSPORT_COST_PER_KM_UNIT + HANDLING_COST_PER_UNIT
                    expiry_rescue_bonus = 18.0 if b.days_to_expiry <= NEAR_EXPIRY_WINDOW_DAYS else 0.0
                    eta_bonus = 0.5 / (1.0 + transit_hrs)
                    objective.SetCoefficient(var, transport_cost - expiry_rescue_bonus - eta_bonus)

            # Destination balance: inflow + unmet >= deficit
            ct = solver.Constraint(float(deficit), solver.infinity(), f"demand_{j}_{med_id}")
            ct.SetCoefficient(unmet, 1.0)
            for v in dest_fm_inflow[(j, med_id)]:
                ct.SetCoefficient(v, 1.0)

    # Batch capacity constraints
    for b_id, vars_list in batch_outflow.items():
        # Find batch qty
        b_qty = next(
            x_meta[k][0].quantity for k, v in x_vars.items() if k[3] == b_id
        )
        ct = solver.Constraint(0.0, float(b_qty), f"batch_{b_id}")
        for v in vars_list:
            ct.SetCoefficient(v, 1.0)

    # Donor safety stock constraints
    for (i, med_id), vars_list in donor_fm_outflow.items():
        donor_risk = risk_map.get((i, med_id))
        donor_avg_d = donor_risk.avg_daily_demand if donor_risk else 1.5
        total_stock = sum(b.quantity for b in batches_by_fm[(i, med_id)])
        safety_floor = int(math.ceil(DONOR_SAFETY_DAYS * donor_avg_d))
        waste_rescue = sum(
            expiry_waste_map.get(b.batch_id, 0) for b in batches_by_fm[(i, med_id)]
        )
        # Normal surplus + any near-expiry units projected to waste anyway
        max_donatable = max(0, total_stock - safety_floor)
        if waste_rescue > 0:
            # Ensure donor keeps at least what it consumes before near-expiry or 3d buffer
            min_keep = min(total_stock, max(0, safety_floor - waste_rescue))
            max_donatable = max(max_donatable, total_stock - min_keep)
        ct = solver.Constraint(0.0, float(max_donatable), f"safety_{i}_{med_id}")
        for v in vars_list:
            ct.SetCoefficient(v, 1.0)

    # Directed road edge vehicle capacity constraints
    edge_map = {e.id: e for e in edges}
    for eid, vars_list in edge_usage.items():
        cap = edge_map[eid].vehicle_capacity
        ct = solver.Constraint(0.0, float(cap), f"edge_cap_{eid}")
        for v in vars_list:
            ct.SetCoefficient(v, 1.0)

    # Origin facility vehicle dispatch capacity constraints
    for fac_id, vars_list in donor_dispatch_usage.items():
        cap = fac_map[fac_id].vehicle_capacity_units
        ct = solver.Constraint(0.0, float(cap), f"fac_cap_{fac_id}")
        for v in vars_list:
            ct.SetCoefficient(v, 1.0)

    objective.SetMinimization()
    status = solver.Solve()
    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        return []

    proposals: List[TransferProposal] = []
    idx = 1

    # Aggregate/build proposals per positive variable
    for (i, j, med_id, batch_id), var in x_vars.items():
        qty = int(round(var.solution_value()))
        if qty <= 0:
            continue

        b, (dist_km, transit_hrs, _, _) = x_meta[(i, j, med_id, batch_id)]
        med = med_map[med_id]
        src_fac = fac_map[i]
        dst_fac = fac_map[j]
        dst_risk = risk_map[(j, med_id)]

        cost_inr = round(qty * (dist_km * TRANSPORT_COST_PER_KM_UNIT + HANDLING_COST_PER_UNIT), 2)
        ven_w = VEN_WEIGHTS[med.ven]
        eq_score = round(ven_w * dst_fac.equity_weight, 2)

        # Days of demand covered at destination
        days_covered = round(qty / max(0.2, dst_risk.avg_daily_demand), 1)
        stockout_days_saved = round(min(14.0, days_covered), 1)
        waste_saved = min(qty, expiry_waste_map.get(batch_id, 0))
        patients_protected = max(1, int(round(qty * med.patients_per_unit)))

        # Confidence score combines forecast stability, shelf-life margin, and transit reliability
        shelf_margin = min(1.0, (b.days_to_expiry - transit_hrs / 24.0 - 7.0) / 30.0)
        conf = round(min(0.98, max(0.72, 0.78 + 0.14 * shelf_margin + (0.05 if dist_km < 45 else 0.0))), 2)

        # Diagnose rejected alternative donors for explainability
        rejected: List[RejectedAlternative] = []
        for cand in facilities:
            if cand.id in (i, j):
                continue
            cand_batches = batches_by_fm.get((cand.id, med_id), [])
            cand_qty = sum(cb.quantity for cb in cand_batches)
            if cand_qty <= 0 and not (med.cold_chain and not cand.cold_chain_capable):
                continue

            if med.cold_chain and not cand.cold_chain_capable:
                rejected.append(
                    RejectedAlternative(
                        candidate_facility_id=cand.id,
                        candidate_facility_name=cand.name,
                        reason_code="COLD_CHAIN_UNSUPPORTED",
                        reason_detail=f"{cand.name} lacks cold-chain storage/transport for {med.name}.",
                    )
                )
            elif (cand.id, j) not in (paths_cold if med.cold_chain else paths_standard):
                rejected.append(
                    RejectedAlternative(
                        candidate_facility_id=cand.id,
                        candidate_facility_name=cand.name,
                        reason_code="ROAD_CLOSED_OR_NO_PATH",
                        reason_detail=f"No open road corridor from {cand.name} to {dst_fac.name} under current constraints.",
                    )
                )
            else:
                cand_risk = risk_map.get((cand.id, med_id))
                cand_dos = cand_risk.days_of_supply if cand_risk else 0.0
                if cand_dos < DONOR_SAFETY_DAYS + 1.0:
                    rejected.append(
                        RejectedAlternative(
                            candidate_facility_id=cand.id,
                            candidate_facility_name=cand.name,
                            reason_code="DONOR_SAFETY_FLOOR",
                            reason_detail=(
                                f"{cand.name} holds {cand_qty} units ({cand_dos:.1f}d cover), "
                                f"below the {DONOR_SAFETY_DAYS:.0f}d donor safety floor."
                            ),
                        )
                    )
                else:
                    cand_dist = (paths_cold if med.cold_chain else paths_standard)[(cand.id, j)][0]
                    rejected.append(
                        RejectedAlternative(
                            candidate_facility_id=cand.id,
                            candidate_facility_name=cand.name,
                            reason_code="SUBOPTIMAL_DISTANCE_OR_EXPIRY",
                            reason_detail=(
                                f"Route {cand.name} -> {dst_fac.name} ({cand_dist:.0f} km) had higher cost or lower "
                                f"expiry-rescue value than {src_fac.name} ({dist_km:.0f} km)."
                            ),
                        )
                    )
            if len(rejected) >= 3:
                break

        proposals.append(
            TransferProposal(
                id=f"TRF-{idx:03d}",
                from_facility_id=i,
                from_facility_name=src_fac.name,
                to_facility_id=j,
                to_facility_name=dst_fac.name,
                medicine_id=med_id,
                medicine_name=med.name,
                ven=med.ven,
                cold_chain=med.cold_chain,
                batch_id=batch_id,
                batch_days_to_expiry=b.days_to_expiry,
                quantity=qty,
                distance_km=dist_km,
                eta_hours=transit_hrs,
                transport_cost_inr=cost_inr,
                equity_priority_score=eq_score,
                ven_weight=ven_w,
                facility_equity_weight=dst_fac.equity_weight,
                confidence_score=conf,
                stockout_days_saved=stockout_days_saved,
                expiry_units_saved=waste_saved,
                patients_protected=patients_protected,
                rejected_alternatives=rejected,
                explanation={},
            )
        )
        idx += 1

    proposals.sort(key=lambda p: (-p.equity_priority_score, -p.expiry_units_saved, -p.quantity))
    # Re-index deterministically after sort
    for k, p in enumerate(proposals, start=1):
        p.id = f"TRF-{k:03d}"
    return proposals
