"""Lightweight Vercel Serverless FastAPI entrypoint (<15MB bundle, pure Python + FastAPI)."""
from __future__ import annotations

import heapq
import json
import math
import os
import random
import re
import sys
from collections import defaultdict
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

os.environ.setdefault("MEDIFLOW_DB_PATH", "/tmp/mediflow.db")

BACKEND_DIR = str(Path(__file__).resolve().parent.parent / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.config import (
    DEFAULT_BUDGET_CAP_INR,
    DONOR_SAFETY_DAYS,
    FORECAST_HORIZON_DAYS,
    HANDLING_COST_PER_UNIT,
    HISTORY_DAYS,
    MIN_EXPIRY_AFTER_ARRIVAL_DAYS,
    NEAR_EXPIRY_WINDOW_DAYS,
    REFERENCE_DATE,
    SCENARIO_PRESETS,
    SEED,
    TRANSPORT_COST_PER_KM_UNIT,
    VEN_WEIGHTS,
)
from app.counterfactual import run_counterfactual_simulation
from app.db import (
    get_anomaly_statuses,
    get_audit_log,
    get_decisions_for_scenario,
    init_db,
    reset_decisions,
    save_decision,
    set_anomaly_status,
)
from app.expiry import simulate_fefo_expiry
from app.explainer import enrich_explanations
from app.procurement import compute_procurement_plan
from app.schemas import (
    ApprovalActionRequest,
    BatchRecord,
    CopilotRequest,
    CopilotResponse,
    CopilotToolCall,
    DataQualityAnomaly,
    Facility,
    ForecastPoint,
    Medicine,
    RejectedAlternative,
    RoadEdge,
    StockoutRiskItem,
    StressTestParams,
    TransferProposal,
)

app = FastAPI(title="MediFlow AI Serverless API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _build_facilities() -> List[Facility]:
    return [
        Facility(id="DH-01", code="DH-01", name="Nashik District Civil Hospital (Hub)", brief_alias="District Hub", facility_type="DH", lat=19.9975, lng=73.7898, cold_chain_capable=True, vehicle_capacity_units=1200, equity_weight=1.00, remoteness_score=0.10, catchment_population=240000),
        Facility(id="CHC-01", code="CHC-01", name="Sinnar CHC (Facility A)", brief_alias="Facility A", facility_type="CHC", lat=19.8452, lng=73.9986, cold_chain_capable=True, vehicle_capacity_units=450, equity_weight=1.18, remoteness_score=0.35, catchment_population=92000),
        Facility(id="CHC-02", code="CHC-02", name="Igatpuri CHC (Facility B)", brief_alias="Facility B", facility_type="CHC", lat=19.6953, lng=73.5628, cold_chain_capable=True, vehicle_capacity_units=420, equity_weight=1.28, remoteness_score=0.52, catchment_population=78000),
        Facility(id="CHC-03", code="CHC-03", name="Trimbak CHC (Facility C)", brief_alias="Facility C", facility_type="CHC", lat=19.9322, lng=73.5307, cold_chain_capable=True, vehicle_capacity_units=400, equity_weight=1.32, remoteness_score=0.58, catchment_population=68000),
        Facility(id="PHC-01", code="PHC-01", name="Ozar PHC", facility_type="PHC", lat=20.0956, lng=73.9242, cold_chain_capable=True, vehicle_capacity_units=220, equity_weight=1.22, remoteness_score=0.40, catchment_population=34000),
        Facility(id="PHC-02", code="PHC-02", name="Ghoti PHC", facility_type="PHC", lat=19.7219, lng=73.6215, cold_chain_capable=True, vehicle_capacity_units=200, equity_weight=1.38, remoteness_score=0.65, catchment_population=29000),
        Facility(id="PHC-03", code="PHC-03", name="Peint Tribal PHC", facility_type="PHC", lat=20.2591, lng=73.4955, cold_chain_capable=True, vehicle_capacity_units=160, equity_weight=1.55, remoteness_score=0.86, catchment_population=25000),
        Facility(id="PHC-04", code="PHC-04", name="Surgana Remote PHC", facility_type="PHC", lat=20.5673, lng=73.6194, cold_chain_capable=False, vehicle_capacity_units=140, equity_weight=1.60, remoteness_score=0.94, catchment_population=22000),
        Facility(id="PHC-05", code="PHC-05", name="Dindori PHC", facility_type="PHC", lat=20.2035, lng=73.8371, cold_chain_capable=True, vehicle_capacity_units=200, equity_weight=1.26, remoteness_score=0.46, catchment_population=36000),
        Facility(id="PHC-06", code="PHC-06", name="Kalwan Rural PHC", facility_type="PHC", lat=20.4910, lng=74.0273, cold_chain_capable=False, vehicle_capacity_units=160, equity_weight=1.48, remoteness_score=0.79, catchment_population=27000),
    ]


def _build_edges(closed_road: Optional[str] = None) -> List[RoadEdge]:
    raw_links = [
        ("DH-01", "CHC-01", 29.0, 0.9, 500, True),
        ("DH-01", "CHC-02", 46.0, 1.5, 450, True),
        ("DH-01", "CHC-03", 28.0, 1.0, 420, True),
        ("DH-01", "PHC-01", 21.0, 0.6, 260, True),
        ("DH-01", "PHC-05", 25.0, 0.8, 260, True),
        ("CHC-01", "CHC-02", 52.0, 1.6, 360, True),
        ("CHC-02", "CHC-03", 31.0, 1.1, 340, True),
        ("CHC-01", "CHC-03", 50.0, 1.5, 360, True),
        ("CHC-01", "PHC-01", 34.0, 1.1, 220, True),
        ("CHC-02", "PHC-02", 11.0, 0.4, 240, True),
        ("CHC-03", "PHC-03", 44.0, 1.8, 180, True),
        ("PHC-03", "PHC-04", 39.0, 1.9, 140, False),
        ("PHC-05", "PHC-04", 54.0, 2.3, 150, False),
        ("PHC-05", "PHC-06", 42.0, 1.5, 180, False),
        ("PHC-01", "PHC-05", 22.0, 0.7, 220, True),
        ("PHC-02", "CHC-03", 29.0, 1.0, 220, True),
    ]
    edges: List[RoadEdge] = []
    for u, v, dist, hrs, cap, cc in raw_links:
        fwd_id, rev_id = f"{u}->{v}", f"{v}->{u}"
        closed = closed_road in (fwd_id, rev_id)
        edges.append(RoadEdge(id=fwd_id, from_id=u, to_id=v, distance_km=dist, transit_hours=hrs, vehicle_capacity=cap, cold_chain_capable=cc, is_closed=closed))
        edges.append(RoadEdge(id=rev_id, from_id=v, to_id=u, distance_km=dist, transit_hours=hrs, vehicle_capacity=cap, cold_chain_capable=cc, is_closed=closed))
    return edges


def _build_medicines() -> List[Medicine]:
    specs = [
        ("MED-01", "Paracetamol 500mg (10-tab)", "Medicine X", "Analgesic/Antipyretic", "V", 12.0, 365, 5, False, 1.0, "dengue"),
        ("MED-02", "Amoxicillin 500mg Cap", "Medicine Y", "Antibiotic", "E", 38.0, 300, 6, False, 0.5, "respiratory"),
        ("MED-03", "ORS Packets (WHO)", "Medicine Z", "Rehydration", "V", 16.0, 365, 4, False, 0.5, "monsoon"),
        ("MED-04", "Regular Insulin 40IU/ml", None, "Endocrine", "V", 210.0, 180, 7, True, 0.2, "stable"),
        ("MED-05", "Oxytocin 10IU Inj", None, "Maternal Care", "V", 45.0, 180, 6, True, 1.0, "stable"),
        ("MED-06", "Metformin 500mg Tab", None, "Endocrine", "E", 18.0, 365, 5, False, 0.5, "stable"),
        ("MED-07", "TLD ARV Regimen (30-tab)", None, "Antiretroviral", "V", 420.0, 365, 10, False, 0.05, "stable"),
        ("MED-08", "Anti-Snake Venom Vial", None, "Emergency Antitoxin", "V", 680.0, 240, 8, True, 0.25, "monsoon"),
        ("MED-09", "TT / OPV Cold-Chain Vial", None, "Immunization", "V", 95.0, 150, 7, True, 5.0, "stable"),
        ("MED-10", "Azithromycin 500mg Tab", None, "Antibiotic", "E", 52.0, 300, 6, False, 0.35, "respiratory"),
        ("MED-11", "Ceftriaxone 1g IV Vial", None, "Antibiotic", "V", 74.0, 270, 7, False, 0.5, "dengue"),
        ("MED-12", "Artesunate 60mg Inj", None, "Antimalarial", "V", 115.0, 240, 7, False, 0.5, "monsoon"),
        ("MED-13", "Doxycycline 100mg Cap", None, "Antibiotic", "E", 24.0, 365, 5, False, 0.5, "monsoon"),
        ("MED-14", "Salbutamol Inhaler", None, "Respiratory", "E", 110.0, 365, 6, False, 0.1, "respiratory"),
        ("MED-15", "Amlodipine 5mg Tab", None, "Cardiovascular", "E", 14.0, 365, 5, False, 0.5, "stable"),
        ("MED-16", "Atenolol 50mg Tab", None, "Cardiovascular", "E", 16.0, 365, 5, False, 0.5, "stable"),
        ("MED-17", "Iron + Folic Acid Tab", None, "Maternal Supplement", "E", 10.0, 365, 5, False, 0.2, "stable"),
        ("MED-18", "Zinc Sulphate 20mg Tab", None, "Pediatric", "E", 12.0, 365, 5, False, 0.5, "monsoon"),
        ("MED-19", "Dextrose 5% 500ml IV", None, "IV Fluids", "V", 58.0, 270, 6, False, 0.5, "dengue"),
        ("MED-20", "Ringer's Lactate 500ml IV", None, "IV Fluids", "V", 62.0, 270, 6, False, 0.5, "dengue"),
        ("MED-21", "Adrenaline 1mg/ml Amp", None, "Emergency", "V", 28.0, 210, 7, False, 1.0, "stable"),
        ("MED-22", "Hydrocortisone 100mg Inj", None, "Emergency", "E", 48.0, 240, 6, False, 0.5, "respiratory"),
        ("MED-23", "Rifampicin + INH Kit", None, "Anti-TB", "V", 165.0, 300, 9, False, 0.1, "stable"),
        ("MED-24", "Cetirizine 10mg Tab", None, "Antihistamine", "N", 9.0, 365, 4, False, 0.5, "respiratory"),
        ("MED-25", "Vitamin A Solution 100ml", None, "Nutrition", "N", 42.0, 240, 6, False, 2.0, "stable"),
    ]
    return [Medicine(id=m[0], name=m[1], brief_alias=m[2], category=m[3], ven=m[4], unit_cost_inr=m[5], shelf_life_days=m[6], lead_time_days=m[7], cold_chain=m[8], patients_per_unit=m[9], surge_profile=m[10]) for m in specs]


def _pure_holt_winters(series: List[float], horizon: int) -> Tuple[List[float], float]:
    """Pure-Python additive Holt-Winters seasonal smoothing (period=7)."""
    n = len(series)
    alpha, beta, gamma = 0.25, 0.05, 0.2
    level = sum(series[:7]) / 7.0
    trend = (sum(series[7:14]) - sum(series[:7])) / 49.0
    season = [series[i] - level for i in range(7)]
    resids: List[float] = []
    for t in range(n):
        s_idx = t % 7
        pred = max(0.1, level + trend + season[s_idx])
        resids.append(series[t] - pred)
        new_level = alpha * (series[t] - season[s_idx]) + (1 - alpha) * (level + trend)
        trend = beta * (new_level - level) + (1 - beta) * trend
        season[s_idx] = gamma * (series[t] - new_level) + (1 - gamma) * season[s_idx]
        level = new_level
    preds = [max(0.1, level + (h + 1) * trend * 0.5 + season[(n + h) % 7]) for h in range(horizon)]
    mean_r = sum(resids) / max(1, len(resids))
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in resids) / max(1, len(resids)))
    return preds, max(0.35, std_r)


@lru_cache(maxsize=1)
def _base_series_cache() -> Dict[Tuple[str, str], Dict[str, Any]]:
    rng = random.Random(SEED)
    facs = _build_facilities()
    meds = _build_medicines()
    fac_scale = {"DH-01": 4.2, "CHC-01": 1.9, "CHC-02": 1.6, "CHC-03": 1.5, "PHC-01": 0.9, "PHC-02": 0.85, "PHC-03": 0.75, "PHC-04": 0.7, "PHC-05": 0.95, "PHC-06": 0.8}
    med_base = {"MED-01": 10.0, "MED-02": 6.5, "MED-03": 9.5, "MED-04": 2.4, "MED-05": 1.6, "MED-06": 5.2, "MED-07": 2.0, "MED-08": 0.8, "MED-09": 3.0, "MED-10": 4.2, "MED-11": 2.8, "MED-12": 2.2, "MED-13": 3.5, "MED-14": 2.1, "MED-15": 4.8, "MED-16": 3.9, "MED-17": 6.2, "MED-18": 4.5, "MED-19": 3.6, "MED-20": 4.0, "MED-21": 1.2, "MED-22": 1.8, "MED-23": 2.5, "MED-24": 5.5, "MED-25": 2.6}
    dow_weights = [1.18, 1.14, 1.05, 1.00, 1.04, 1.12, 0.47]
    start_date = REFERENCE_DATE - timedelta(days=HISTORY_DAYS - 1)
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for f in facs:
        for m in meds:
            base = med_base[m.id] * fac_scale[f.id]
            series = []
            for idx in range(HISTORY_DAYS):
                d = start_date + timedelta(days=idx)
                seasonal = 1.48 if (m.surge_profile == "monsoon" and d.month in (7, 8, 9)) else (1.42 if (m.surge_profile == "dengue" and d.month in (8, 9, 10)) else (1.34 if (m.surge_profile == "respiratory" and d.month in (11, 12, 1)) else (1.08 if d.month in (11, 12, 1) else 1.0)))
                mu = max(0.3, base * dow_weights[d.weekday()] * seasonal)
                series.append(float(max(0, round(rng.gauss(mu, max(0.6, 0.18 * mu))))))
            bt_preds, _ = _pure_holt_winters(series[:-30], 30)
            test = series[-30:]
            abs_err = [abs(t - p) for t, p in zip(test, bt_preds)]
            wape = round(sum(abs_err) / max(1.0, sum(test)) * 100.0, 1)
            mape = round(sum(e / max(1.0, t) for e, t in zip(abs_err, test)) / len(test) * 100.0, 1)
            fwd, resid_std = _pure_holt_winters(series, FORECAST_HORIZON_DAYS)
            out[(f.id, m.id)] = {
                "mean": sum(series) / len(series),
                "base_preds": fwd,
                "resid_std": resid_std,
                "wape": wape,
                "mape": mape,
            }
    return out


def _compute_shortest_paths(facilities: List[Facility], edges: List[RoadEdge], require_cold_chain: bool) -> Dict[Tuple[str, str], Tuple[float, float, int, List[str]]]:
    adj: Dict[str, List[RoadEdge]] = defaultdict(list)
    fac_map = {f.id: f for f in facilities}
    for e in edges:
        if not e.is_closed and (not require_cold_chain or e.cold_chain_capable):
            adj[e.from_id].append(e)
    paths: Dict[Tuple[str, str], Tuple[float, float, int, List[str]]] = {}
    for src in facilities:
        if require_cold_chain and not src.cold_chain_capable:
            continue
        pq: List[Tuple[float, float, int, str, List[str]]] = [(0.0, 0.0, 10**9, src.id, [])]
        best = {src.id: 0.0}
        while pq:
            d, h, cap, u, eids = heapq.heappop(pq)
            if d > best.get(u, 1e18) + 1e-9:
                continue
            if u != src.id and (not require_cold_chain or fac_map[u].cold_chain_capable):
                paths[(src.id, u)] = (round(d, 1), round(h, 2), cap, eids)
            for edge in adj[u]:
                nd = d + edge.distance_km
                if nd < best.get(edge.to_id, 1e18):
                    best[edge.to_id] = nd
                    heapq.heappush(pq, (nd, h + edge.transit_hours, min(cap, edge.vehicle_capacity), edge.to_id, eids + [edge.id]))
    return paths


def _compute_state(params: StressTestParams) -> Dict[str, Any]:
    preset = SCENARIO_PRESETS.get(params.scenario, SCENARIO_PRESETS["Normal"])
    closed_road = params.closed_road if params.closed_road is not None else preset["closed_road"]
    facilities = _build_facilities()
    medicines = _build_medicines()
    edges = _build_edges(closed_road=closed_road)
    base_cache = _base_series_cache()
    rng = random.Random(SEED + 101)

    batches: List[BatchRecord] = []
    if params.scenario == "Brief Demo":
        brief_matrix = {
            "MED-01": {"CHC-01": [(5, 160)], "CHC-02": [(35, 10), (65, 140)], "CHC-03": [(20, 120)]},
            "MED-02": {"CHC-01": [(30, 14), (50, 160)], "CHC-02": [(10, 120)], "CHC-03": [(15, 110)]},
            "MED-03": {"CHC-01": [(20, 130)], "CHC-02": [(15, 115)], "CHC-03": [(40, 11), (80, 150)]},
        }
        med_map = {m.id: m for m in medicines}
        for mid, fdict in brief_matrix.items():
            med = med_map[mid]
            for fid, specs in fdict.items():
                for idx, (q, dte) in enumerate(specs, start=1):
                    exp_d = REFERENCE_DATE + timedelta(days=dte)
                    batches.append(BatchRecord(batch_id=f"BRIEF-{mid}-{fid}-B{idx}", facility_id=fid, medicine_id=mid, quantity=q, mfg_date=(exp_d - timedelta(days=med.shelf_life_days)).isoformat(), expiry_date=exp_d.isoformat(), days_to_expiry=dte, unit_cost_inr=med.unit_cost_inr))
        for f in facilities:
            for m in medicines:
                if m.id in brief_matrix and f.id in brief_matrix[m.id]:
                    continue
                avg_d = max(1.0, base_cache[(f.id, m.id)]["mean"])
                qty = max(10, int(round(avg_d * (20 if m.id in brief_matrix else 24))))
                dte = 130 if m.id in brief_matrix else rng.randint(90, 220)
                exp_d = REFERENCE_DATE + timedelta(days=dte)
                batches.append(BatchRecord(batch_id=f"B-{f.id}-{m.id}-1", facility_id=f.id, medicine_id=m.id, quantity=qty, mfg_date=(exp_d - timedelta(days=m.shelf_life_days)).isoformat(), expiry_date=exp_d.isoformat(), days_to_expiry=dte, unit_cost_inr=m.unit_cost_inr))
    else:
        crit = {("CHC-01", "MED-01"): 3.2, ("PHC-02", "MED-03"): 2.8, ("PHC-03", "MED-08"): 3.0, ("CHC-03", "MED-04"): 4.0, ("PHC-01", "MED-19"): 3.5, ("PHC-04", "MED-20"): 2.5, ("PHC-06", "MED-02"): 4.2, ("CHC-02", "MED-05"): 4.5, ("PHC-03", "MED-12"): 3.8}
        surp = {("CHC-02", "MED-01"): (34.0, 12), ("DH-01", "MED-03"): (28.0, 14), ("CHC-01", "MED-04"): (26.0, 11), ("DH-01", "MED-08"): (30.0, 15), ("CHC-03", "MED-19"): (32.0, 13), ("DH-01", "MED-20"): (28.0, 16), ("PHC-05", "MED-02"): (36.0, 11), ("DH-01", "MED-05"): (26.0, 14), ("CHC-01", "MED-12"): (30.0, 12), ("PHC-01", "MED-24"): (48.0, 9)}
        for f in facilities:
            for m in medicines:
                if m.cold_chain and not f.cold_chain_capable:
                    continue
                avg_d = max(1.0, base_cache[(f.id, m.id)]["mean"])
                k = (f.id, m.id)
                if k in crit:
                    q = max(2, int(round(avg_d * crit[k])))
                    dte = rng.randint(75, 160)
                    exp_d = REFERENCE_DATE + timedelta(days=dte)
                    batches.append(BatchRecord(batch_id=f"B-{f.id}-{m.id}-01", facility_id=f.id, medicine_id=m.id, quantity=q, mfg_date=(exp_d - timedelta(days=m.shelf_life_days)).isoformat(), expiry_date=exp_d.isoformat(), days_to_expiry=dte, unit_cost_inr=m.unit_cost_inr))
                elif k in surp:
                    cov, ndte = surp[k]
                    tot = max(25, int(round(avg_d * cov)))
                    nq = max(10, int(round(tot * 0.42)))
                    fq = tot - nq
                    e1 = REFERENCE_DATE + timedelta(days=ndte)
                    batches.append(BatchRecord(batch_id=f"B-{f.id}-{m.id}-EXP", facility_id=f.id, medicine_id=m.id, quantity=nq, mfg_date=(e1 - timedelta(days=m.shelf_life_days)).isoformat(), expiry_date=e1.isoformat(), days_to_expiry=ndte, unit_cost_inr=m.unit_cost_inr))
                    fdte = rng.randint(120, 240)
                    e2 = REFERENCE_DATE + timedelta(days=fdte)
                    batches.append(BatchRecord(batch_id=f"B-{f.id}-{m.id}-FR", facility_id=f.id, medicine_id=m.id, quantity=fq, mfg_date=(e2 - timedelta(days=m.shelf_life_days)).isoformat(), expiry_date=e2.isoformat(), days_to_expiry=fdte, unit_cost_inr=m.unit_cost_inr))
                else:
                    if m.id in ("MED-07", "MED-11", "MED-21"):
                        cov = rng.uniform(3.2, 4.8) if (f.id in ("CHC-03", "PHC-02", "PHC-05") and m.id in ("MED-07", "MED-11")) else rng.uniform(7.5, 9.5)
                    else:
                        cov = rng.uniform(20.0, 38.0) if f.facility_type == "DH" else rng.uniform(14.0, 32.0)
                    tot = max(6, int(round(avg_d * cov)))
                    b1 = int(round(tot * 0.45))
                    b2 = tot - b1
                    for idx, (q, dte) in enumerate([(b1, rng.randint(45, 110)), (b2, rng.randint(140, 260))], start=1):
                        if q > 0:
                            ed = REFERENCE_DATE + timedelta(days=dte)
                            batches.append(BatchRecord(batch_id=f"B-{f.id}-{m.id}-0{idx}", facility_id=f.id, medicine_id=m.id, quantity=q, mfg_date=(ed - timedelta(days=m.shelf_life_days)).isoformat(), expiry_date=ed.isoformat(), days_to_expiry=dte, unit_cost_inr=m.unit_cost_inr))

    anomalies = [
        DataQualityAnomaly(id="DQ-B-ERR-NEG-01", record_type="batch_inventory", facility_id="PHC-02", medicine_id="MED-06", batch_id="B-ERR-NEG-01", observed_value="-14 units", expected_range=">= 0 units", rule_triggered="NEGATIVE_STOCK_GUARD", severity="HIGH", detected_at=REFERENCE_DATE.isoformat()),
        DataQualityAnomaly(id="DQ-B-ERR-DATE-02", record_type="batch_inventory", facility_id="CHC-01", medicine_id="MED-10", batch_id="B-ERR-DATE-02", observed_value="mfg > expiry (-10d)", expected_range="mfg_date < expiry_date", rule_triggered="INVALID_OR_EXPIRED_BATCH_DATE", severity="HIGH", detected_at=REFERENCE_DATE.isoformat()),
        DataQualityAnomaly(id="DQ-CON-PHC-05-MED-01", record_type="daily_consumption", facility_id="PHC-05", medicine_id="MED-01", observed_value="980 units (45x spike)", expected_range="<= 95 units/day", rule_triggered="IMPOSSIBLE_SPIKE_MAD_GUARD", severity="MEDIUM", detected_at=REFERENCE_DATE.isoformat()),
        DataQualityAnomaly(id="DQ-CON-PHC-02-MED-03", record_type="daily_consumption", facility_id="PHC-02", medicine_id="MED-03", observed_value="-18 units", expected_range=">= 0 units/day", rule_triggered="NEGATIVE_CONSUMPTION_GUARD", severity="HIGH", detected_at=REFERENCE_DATE.isoformat()),
    ]
    anom_statuses = get_anomaly_statuses()
    for a in anomalies:
        if a.id in anom_statuses:
            a.status = anom_statuses[a.id]

    stock_map: Dict[Tuple[str, str], int] = defaultdict(int)
    for b in batches:
        if b.days_to_expiry > 0:
            stock_map[(b.facility_id, b.medicine_id)] += b.quantity

    brief_overrides = {("CHC-01", "MED-01"): 1.25, ("CHC-02", "MED-01"): 2.0, ("CHC-03", "MED-01"): 2.5, ("CHC-01", "MED-02"): 2.0, ("CHC-02", "MED-02"): 2.5, ("CHC-03", "MED-02"): 2.5, ("CHC-01", "MED-03"): 2.8, ("CHC-02", "MED-03"): 3.0, ("CHC-03", "MED-03"): 2.5}

    risks: List[StockoutRiskItem] = []
    for f in facilities:
        for m in medicines:
            usable = stock_map.get((f.id, m.id), 0)
            if m.cold_chain and not f.cold_chain_capable and usable == 0:
                continue
            bc = base_cache[(f.id, m.id)]
            preds = list(bc["base_preds"])
            sd = float(bc["resid_std"])
            mult = 1.0 + params.demand_surge_pct / 100.0
            if params.scenario == "Dengue outbreak" and m.surge_profile in ("dengue", "monsoon"):
                mult = max(mult, 1.85) if params.demand_surge_pct == 85.0 else mult * 1.25
            if params.scenario == "Brief Demo" and (f.id, m.id) in brief_overrides:
                scale = (brief_overrides[(f.id, m.id)] * (1.0 + max(0.0, params.demand_surge_pct) / 100.0)) / max(0.1, sum(preds) / len(preds))
                preds = [p * scale for p in preds]
                sd = max(0.25, sd * scale)
            else:
                preds = [p * mult for p in preds]
                sd = max(0.35, sd * math.sqrt(max(1.0, mult)))

            avg_d = sum(preds) / len(preds)
            cum = 0.0
            dos = round(usable / max(0.05, avg_d), 1)
            for idx_d, p in enumerate(preds):
                if cum + p >= usable:
                    dos = round(idx_d + max(0.0, min(1.0, (usable - cum) / max(0.05, p))), 1)
                    break
                cum += p
            exp_date = (REFERENCE_DATE + timedelta(days=int(math.ceil(dos)))).isoformat() if dos <= 45.0 else None
            p7 = round(min(0.999, max(0.001, 1.0 - _norm_cdf((usable - sum(preds[:7])) / max(0.5, sd * math.sqrt(7))))), 3)
            p14 = round(min(0.999, max(p7, 1.0 - _norm_cdf((usable - sum(preds[:14])) / max(0.7, sd * math.sqrt(14))))), 3)
            rlevel = "CRITICAL" if (dos <= 5 or p7 >= 0.65) else ("HIGH" if (dos <= 10 or p14 >= 0.5) else ("MODERATE" if (dos <= 15 or p14 >= 0.25) else "LOW"))
            series_pts = [
                ForecastPoint(day_offset=i + 1, date=(REFERENCE_DATE + timedelta(days=i + 1)).isoformat(), predicted=round(p, 2), lower_80=round(max(0.0, p - 1.282 * sd * math.sqrt(1 + 0.04 * i)), 2), upper_80=round(p + 1.282 * sd * math.sqrt(1 + 0.04 * i), 2), lower_95=round(max(0.0, p - 1.96 * sd * math.sqrt(1 + 0.04 * i)), 2), upper_95=round(p + 1.96 * sd * math.sqrt(1 + 0.04 * i), 2))
                for i, p in enumerate(preds)
            ]
            risks.append(StockoutRiskItem(facility_id=f.id, facility_name=f.name, facility_type=f.facility_type, brief_alias=f.brief_alias, medicine_id=m.id, medicine_name=m.name, medicine_alias=m.brief_alias, ven=m.ven, cold_chain=m.cold_chain, current_usable_stock=usable, avg_daily_demand=round(avg_d, 2), demand_std=round(sd, 2), days_of_supply=dos, expected_stockout_date=exp_date, prob_stockout_7d=p7, prob_stockout_14d=p14, risk_level=rlevel, model_used="Holt-Winters ETS (Seasonal)", backtest_mape=bc["mape"], backtest_wape=bc["wape"], equity_weight=f.equity_weight, priority_score=round(VEN_WEIGHTS[m.ven] * f.equity_weight * (0.4 + p14), 2), forecast_series=series_pts))

    risks.sort(key=lambda r: (-r.prob_stockout_14d, -r.priority_score, r.days_of_supply))
    expiry_risks = simulate_fefo_expiry(batches, risks, facilities, medicines)

    # Pure-Python Global Priority Min-Cost Flow Optimizer (mirrors OR-Tools MILP constraints)
    fac_map = {f.id: f for f in facilities}
    med_map = {m.id: m for m in medicines}
    risk_map = {(r.facility_id, r.medicine_id): r for r in risks}
    waste_map = {e.batch_id: e.projected_wasted_units for e in expiry_risks}
    paths_std = _compute_shortest_paths(facilities, edges, False)
    paths_cold = _compute_shortest_paths(facilities, edges, True)

    batches_fm: Dict[Tuple[str, str], List[BatchRecord]] = defaultdict(list)
    for b in batches:
        batches_fm[(b.facility_id, b.medicine_id)].append(b)
    for k in batches_fm:
        batches_fm[k].sort(key=lambda x: x.days_to_expiry)

    donor_rem_budget: Dict[Tuple[str, str], int] = {}
    batch_rem: Dict[str, int] = {b.batch_id: b.quantity for b in batches}
    for (fid, mid), blist in batches_fm.items():
        dr = risk_map.get((fid, mid))
        avg_d = dr.avg_daily_demand if dr else 1.5
        tot = sum(b.quantity for b in blist)
        sf = int(math.ceil(DONOR_SAFETY_DAYS * avg_d))
        wr = sum(waste_map.get(b.batch_id, 0) for b in blist)
        max_don = max(0, tot - sf)
        if wr > 0:
            max_don = max(max_don, tot - min(tot, max(0, sf - wr)))
        donor_rem_budget[(fid, mid)] = max_don

    edge_rem_cap = {e.id: e.vehicle_capacity for e in edges}
    fac_rem_cap = {f.id: f.vehicle_capacity_units for f in facilities}

    needy_sorted = sorted([r for r in risks if r.days_of_supply < 12.0 or r.prob_stockout_14d >= 0.35], key=lambda r: (-VEN_WEIGHTS[r.ven] * fac_map[r.facility_id].equity_weight, r.days_of_supply))
    transfers: List[TransferProposal] = []
    for dest in needy_sorted:
        med = med_map[dest.medicine_id]
        plookup = paths_cold if med.cold_chain else paths_std
        needed = max(8, int(math.ceil(14.0 * dest.avg_daily_demand))) - dest.current_usable_stock
        if needed <= 0:
            continue
        candidates = []
        for src in facilities:
            if src.id == dest.facility_id or (src.id, dest.facility_id) not in plookup or donor_rem_budget.get((src.id, med.id), 0) <= 0:
                continue
            dist, hrs, _, eids = plookup[(src.id, dest.facility_id)]
            if hrs / 24.0 > max(2.0, dest.days_of_supply + 5.0):
                continue
            for b in batches_fm.get((src.id, med.id), []):
                if batch_rem.get(b.batch_id, 0) > 0 and (b.days_to_expiry - hrs / 24.0) >= MIN_EXPIRY_AFTER_ARRIVAL_DAYS:
                    score = dist * TRANSPORT_COST_PER_KM_UNIT + HANDLING_COST_PER_UNIT - (18.0 if b.days_to_expiry <= NEAR_EXPIRY_WINDOW_DAYS else 0.0)
                    candidates.append((score, src.id, b, dist, hrs, eids))
        candidates.sort(key=lambda c: c[0])
        for _, src_id, b, dist, hrs, eids in candidates:
            if needed <= 0:
                break
            e_cap = min((edge_rem_cap[eid] for eid in eids), default=0)
            avail = min(needed, batch_rem[b.batch_id], donor_rem_budget[(src_id, med.id)], e_cap, fac_rem_cap[src_id])
            if avail <= 0:
                continue
            needed -= avail
            batch_rem[b.batch_id] -= avail
            donor_rem_budget[(src_id, med.id)] -= avail
            fac_rem_cap[src_id] -= avail
            for eid in eids:
                edge_rem_cap[eid] -= avail
            cost_inr = round(avail * (dist * TRANSPORT_COST_PER_KM_UNIT + HANDLING_COST_PER_UNIT), 2)
            eq_score = round(VEN_WEIGHTS[med.ven] * fac_map[dest.facility_id].equity_weight, 2)
            rejected = []
            for cand in facilities:
                if cand.id in (src_id, dest.facility_id):
                    continue
                cr = risk_map.get((cand.id, med.id))
                if med.cold_chain and not cand.cold_chain_capable:
                    rejected.append(RejectedAlternative(candidate_facility_id=cand.id, candidate_facility_name=cand.name, reason_code="COLD_CHAIN_UNSUPPORTED", reason_detail=f"{cand.name} lacks cold-chain support."))
                elif (cand.id, dest.facility_id) not in plookup:
                    rejected.append(RejectedAlternative(candidate_facility_id=cand.id, candidate_facility_name=cand.name, reason_code="ROAD_CLOSED_OR_NO_PATH", reason_detail=f"No open corridor from {cand.name} to {dest.facility_name}."))
                elif cr and cr.days_of_supply < DONOR_SAFETY_DAYS + 1.0:
                    rejected.append(RejectedAlternative(candidate_facility_id=cand.id, candidate_facility_name=cand.name, reason_code="DONOR_SAFETY_FLOOR", reason_detail=f"{cand.name} holds {cr.current_usable_stock}u ({cr.days_of_supply:.1f}d), below {DONOR_SAFETY_DAYS:.0f}d safety floor."))
                if len(rejected) >= 2:
                    break
            transfers.append(TransferProposal(id=f"TRF-{len(transfers)+1:03d}", from_facility_id=src_id, from_facility_name=fac_map[src_id].name, to_facility_id=dest.facility_id, to_facility_name=dest.facility_name, medicine_id=med.id, medicine_name=med.name, ven=med.ven, cold_chain=med.cold_chain, batch_id=b.batch_id, batch_days_to_expiry=b.days_to_expiry, quantity=avail, distance_km=dist, eta_hours=hrs, transport_cost_inr=cost_inr, equity_priority_score=eq_score, ven_weight=VEN_WEIGHTS[med.ven], facility_equity_weight=fac_map[dest.facility_id].equity_weight, confidence_score=0.91, stockout_days_saved=round(min(14.0, avail / max(0.2, dest.avg_daily_demand)), 1), expiry_units_saved=min(avail, waste_map.get(b.batch_id, 0)), patients_protected=max(1, int(round(avail * med.patients_per_unit))), rejected_alternatives=rejected, explanation={}))

    transfers.sort(key=lambda p: (-p.equity_priority_score, -p.expiry_units_saved, -p.quantity))
    for k, p in enumerate(transfers, start=1):
        p.id = f"TRF-{k:03d}"

    procurement = compute_procurement_plan(facilities, medicines, risks, transfers, params.supplier_delay_days, params.budget_cap_inr)
    decisions = get_decisions_for_scenario(params.scenario)
    for t in transfers:
        dec = decisions.get(("transfer", t.id))
        if dec:
            t.status, t.approved_quantity, t.reason_code = dec["status"], dec["approved_quantity"], dec["reason_code"]
    for po in procurement:
        dec = decisions.get(("procurement", po.id))
        if dec:
            po.status = dec["status"]
            if dec["approved_quantity"] is not None:
                po.budget_allocated_qty = dec["approved_quantity"]

    enrich_explanations(risks, transfers, procurement, medicines)
    counterfactual = run_counterfactual_simulation(batches, risks, transfers, procurement, medicines, 30)

    ten_day_risks = [r for r in risks if r.days_of_supply <= 10.0 or r.prob_stockout_14d >= 0.50]
    covered = {(t.to_facility_id, t.medicine_id) for t in transfers if t.status != "rejected"}
    prev_trf = sum(1 for r in ten_day_risks if (r.facility_id, r.medicine_id) in covered)
    need_ord = max(0, len(ten_day_risks) - prev_trf)
    headline = f"{len(ten_day_risks)} stockouts predicted in the next 10 days. {prev_trf} preventable by transfers, {need_ord} need orders." if ten_day_risks else "0 critical stockouts predicted in the next 10 days."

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
            "preventable_by_transfers": prev_trf,
            "need_orders": need_ord,
            "transfer_proposals": len(transfers),
            "procurement_orders": len(procurement),
            "expiry_at_risk_batches": sum(1 for e in expiry_risks if e.projected_wasted_units > 0),
            "quarantined_anomalies": sum(1 for a in anomalies if a.status == "quarantined"),
            "avg_backtest_mape": round(sum(r.backtest_mape for r in risks) / max(1, len(risks)), 1),
            "avg_backtest_wape": round(sum(r.backtest_wape for r in risks) / max(1, len(risks)), 1),
        },
        "facilities": facilities,
        "medicines": medicines,
        "road_edges": edges,
        "anomalies": anomalies,
        "stockout_risks": risks,
        "expiry_risks": expiry_risks,
        "transfer_proposals": transfers,
        "procurement_plan": procurement,
        "counterfactual": counterfactual,
    }


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "mediflow-ai", "runtime": "vercel-serverless"}


@app.get("/api/dashboard")
def get_dashboard(
    scenario: str = Query("Normal"),
    demand_surge_pct: Optional[float] = Query(None),
    supplier_delay_days: Optional[int] = Query(None),
    closed_road: Optional[str] = Query(None),
    budget_cap_inr: Optional[float] = Query(None),
) -> dict:
    preset = SCENARIO_PRESETS.get(scenario, SCENARIO_PRESETS["Normal"])
    return _compute_state(
        StressTestParams(
            scenario=preset["name"],
            demand_surge_pct=demand_surge_pct if demand_surge_pct is not None else preset["demand_surge_pct"],
            supplier_delay_days=supplier_delay_days if supplier_delay_days is not None else preset["supplier_delay_days"],
            closed_road=closed_road if closed_road != "" else preset["closed_road"],
            budget_cap_inr=budget_cap_inr if budget_cap_inr is not None else DEFAULT_BUDGET_CAP_INR,
        )
    )


@app.post("/api/stress-test")
def stress_test(params: StressTestParams) -> dict:
    return _compute_state(params)


@app.post("/api/approvals")
def approvals(req: ApprovalActionRequest, scenario: str = Query("Normal")) -> dict:
    state = _compute_state(StressTestParams(scenario=scenario))
    prev_qty = None
    if req.item_type == "transfer":
        m = next((t for t in state["transfer_proposals"] if t.id == req.item_id), None)
        if not m:
            raise HTTPException(status_code=404, detail="Transfer not found")
        prev_qty = m.quantity
    else:
        m = next((p for p in state["procurement_plan"] if p.id == req.item_id), None)
        if not m:
            raise HTTPException(status_code=404, detail="PO not found")
        prev_qty = m.budget_allocated_qty
    new_qty = req.edited_quantity if (req.action == "edit" and req.edited_quantity is not None) else (0 if req.action == "reject" else prev_qty)
    entry = save_decision(scenario, req.item_type, req.item_id, req.action, prev_qty, new_qty, req.reason_code, req.reviewer, req.notes)
    return {"status": "saved", "audit_entry": entry}


@app.get("/api/audit-log")
def audit_log(limit: int = Query(100)) -> dict:
    return {"entries": get_audit_log(limit=limit)}


@app.post("/api/anomalies/{anomaly_id}/resolve")
def resolve_anom(anomaly_id: str, status: str = Query("resolved")) -> dict:
    set_anomaly_status(anomaly_id, status)
    return {"anomaly_id": anomaly_id, "status": status}


@app.post("/api/seed")
def seed_ep() -> dict:
    reset_decisions()
    return {"status": "seeded"}


@app.post("/api/copilot")
def copilot_ep(req: CopilotRequest) -> CopilotResponse:
    q = req.question.strip()
    ql = q.lower()
    base_params = StressTestParams(scenario=req.scenario, demand_surge_pct=req.demand_surge_pct, supplier_delay_days=req.supplier_delay_days, closed_road=req.closed_road, budget_cap_inr=req.budget_cap_inr)
    state = _compute_state(base_params)
    tcalls: List[CopilotToolCall] = []
    steps: List[str] = []

    med_id = next((m.id for m in state["medicines"] if m.id.lower() in ql or m.name.lower().split()[0] in ql or (m.brief_alias and m.brief_alias.lower() in ql) or ("ors" in ql and "ors" in m.name.lower()) or ("snake" in ql and "snake" in m.name.lower())), None)
    fac_id = next((f.id for f in state["facilities"] if f.id.lower() in ql or (f.brief_alias and f.brief_alias.lower() in ql) or f.name.lower().split()[0] in ql or (f.id == "CHC-02" and "chc-2" in ql)), None)

    if "road" in ql and ("close" in ql or "block" in ql):
        target_road = "DH-01->CHC-02"
        st2 = _compute_state(base_params.model_copy(update={"closed_road": target_road}))
        res = {"closed_road": target_road, "rerouted_transfers": len(st2["transfer_proposals"]), "residual_stockout_days": st2["counterfactual"].mediflow_stockout_days}
        tcalls.append(CopilotToolCall(tool_name="simulate_road_closure_reoptimize", arguments={"closed_road": target_road}, result_summary=res))
        steps.append(f"Re-ran shortest open-road network with closed_road='{target_road}'; generated {res['rerouted_transfers']} rerouted transfers.")
        ans = f"Simulating `{target_road}` closure: network re-optimizes with **{res['rerouted_transfers']} rerouted transfers** (30d residual stockout-days: **{res['residual_stockout_days']}**)."
    elif "donor" in ql:
        mid = med_id or "MED-01"
        donors = [
            {"facility": r.facility_name, "stock": r.current_usable_stock, "dos": r.days_of_supply}
            for r in state["stockout_risks"]
            if r.medicine_id == mid and r.days_of_supply > DONOR_SAFETY_DAYS + 1
        ][:4]
        tcalls.append(CopilotToolCall(tool_name="find_donors", arguments={"medicine_id": mid}, result_summary=donors))
        steps.append(f"Scanned facilities above {DONOR_SAFETY_DAYS}d safety stock for {mid}.")
        ans = "Top eligible donors: " + (", ".join(f"**{d['facility']}** ({d['stock']}u, {d['dos']}d)" for d in donors) or "none above safety floor.")
    else:
        ftype = "PHC" if "phc" in ql else None
        max_d = 5.0 if ("friday" in ql or "5 day" in ql) else 10.0
        matches = [r for r in state["stockout_risks"] if (not med_id or r.medicine_id == med_id) and (not fac_id or r.facility_id == fac_id) and (not ftype or r.facility_type == ftype) and r.days_of_supply <= max_d]
        summary = [{"facility": r.facility_name, "med": r.medicine_name, "stock": r.current_usable_stock, "dos": r.days_of_supply, "stockout_date": r.expected_stockout_date} for r in matches[:5]]
        tcalls.append(CopilotToolCall(tool_name="get_forecast", arguments={"medicine_id": med_id, "facility_type": ftype, "max_days": max_d}, result_summary=summary))
        steps.append(f"Queried Holt-Winters forecasts for horizon <= {max_d:.0f}d; matched {len(matches)} alerts.")
        ans = (f"**{len(matches)}** facility-medicine alert(s) within {max_d:.0f} days: " + "; ".join(f"**{s['facility']}** ({s['med']}: {s['stock']}u, {s['dos']}d, {s['stockout_date']})" for s in summary)) if summary else "No matching facilities cross zero stock within that window."

    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        try:
            prompt = f"Answer concisely using ONLY these tool results:\n{json.dumps([tc.model_dump() for tc in tcalls], default=str)}\nQuestion: {q}"
            r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}", json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=8.0)
            if r.status_code == 200:
                return CopilotResponse(answer=r.json()["candidates"][0]["content"]["parts"][0]["text"].strip(), grounded_by="gemini", tool_calls=tcalls, calculation_steps=steps)
        except Exception:
            pass
    return CopilotResponse(answer=ans, grounded_by="deterministic_tool_engine", tool_calls=tcalls, calculation_steps=steps)
