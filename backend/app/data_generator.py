"""Seeded, reproducible Indian district health network & medicine supply simulator."""
from __future__ import annotations

from datetime import timedelta
from typing import Dict, List, Tuple, Any
import numpy as np
import pandas as pd

from .config import SEED, REFERENCE_DATE, HISTORY_DAYS
from .schemas import Facility, RoadEdge, Medicine, BatchRecord


def build_facilities() -> List[Facility]:
    """1 District Hospital (hub), 3 CHCs (A, B, C), 6 PHCs in Nashik Rural District."""
    return [
        Facility(
            id="DH-01",
            code="DH-01",
            name="Nashik District Civil Hospital (Hub)",
            brief_alias="District Hub",
            facility_type="DH",
            lat=19.9975,
            lng=73.7898,
            cold_chain_capable=True,
            vehicle_capacity_units=1200,
            equity_weight=1.00,
            remoteness_score=0.10,
            catchment_population=240000,
        ),
        Facility(
            id="CHC-01",
            code="CHC-01",
            name="Sinnar CHC (Facility A)",
            brief_alias="Facility A",
            facility_type="CHC",
            lat=19.8452,
            lng=73.9986,
            cold_chain_capable=True,
            vehicle_capacity_units=450,
            equity_weight=1.18,
            remoteness_score=0.35,
            catchment_population=92000,
        ),
        Facility(
            id="CHC-02",
            code="CHC-02",
            name="Igatpuri CHC (Facility B)",
            brief_alias="Facility B",
            facility_type="CHC",
            lat=19.6953,
            lng=73.5628,
            cold_chain_capable=True,
            vehicle_capacity_units=420,
            equity_weight=1.28,
            remoteness_score=0.52,
            catchment_population=78000,
        ),
        Facility(
            id="CHC-03",
            code="CHC-03",
            name="Trimbak CHC (Facility C)",
            brief_alias="Facility C",
            facility_type="CHC",
            lat=19.9322,
            lng=73.5307,
            cold_chain_capable=True,
            vehicle_capacity_units=400,
            equity_weight=1.32,
            remoteness_score=0.58,
            catchment_population=68000,
        ),
        Facility(
            id="PHC-01",
            code="PHC-01",
            name="Ozar PHC",
            facility_type="PHC",
            lat=20.0956,
            lng=73.9242,
            cold_chain_capable=True,
            vehicle_capacity_units=220,
            equity_weight=1.22,
            remoteness_score=0.40,
            catchment_population=34000,
        ),
        Facility(
            id="PHC-02",
            code="PHC-02",
            name="Ghoti PHC",
            facility_type="PHC",
            lat=19.7219,
            lng=73.6215,
            cold_chain_capable=True,
            vehicle_capacity_units=200,
            equity_weight=1.38,
            remoteness_score=0.65,
            catchment_population=29000,
        ),
        Facility(
            id="PHC-03",
            code="PHC-03",
            name="Peint Tribal PHC",
            facility_type="PHC",
            lat=20.2591,
            lng=73.4955,
            cold_chain_capable=True,
            vehicle_capacity_units=160,
            equity_weight=1.55,
            remoteness_score=0.86,
            catchment_population=25000,
        ),
        Facility(
            id="PHC-04",
            code="PHC-04",
            name="Surgana Remote PHC",
            facility_type="PHC",
            lat=20.5673,
            lng=73.6194,
            cold_chain_capable=False,  # Cold-chain constraint test node
            vehicle_capacity_units=140,
            equity_weight=1.60,
            remoteness_score=0.94,
            catchment_population=22000,
        ),
        Facility(
            id="PHC-05",
            code="PHC-05",
            name="Dindori PHC",
            facility_type="PHC",
            lat=20.2035,
            lng=73.8371,
            cold_chain_capable=True,
            vehicle_capacity_units=200,
            equity_weight=1.26,
            remoteness_score=0.46,
            catchment_population=36000,
        ),
        Facility(
            id="PHC-06",
            code="PHC-06",
            name="Kalwan Rural PHC",
            facility_type="PHC",
            lat=20.4910,
            lng=74.0273,
            cold_chain_capable=False,
            vehicle_capacity_units=160,
            equity_weight=1.48,
            remoteness_score=0.79,
            catchment_population=27000,
        ),
    ]


def build_road_edges(closed_road: str | None = None) -> List[RoadEdge]:
    """Bidirectional district road network with distances, transit times, and vehicle limits."""
    raw_links = [
        # Hub to CHCs
        ("DH-01", "CHC-01", 29.0, 0.9, 500, True),
        ("DH-01", "CHC-02", 46.0, 1.5, 450, True),
        ("DH-01", "CHC-03", 28.0, 1.0, 420, True),
        # Hub to nearby PHCs
        ("DH-01", "PHC-01", 21.0, 0.6, 260, True),
        ("DH-01", "PHC-05", 25.0, 0.8, 260, True),
        # Inter-CHC corridors (critical for lateral transfers & Brief Demo A<->B<->C)
        ("CHC-01", "CHC-02", 52.0, 1.6, 360, True),
        ("CHC-02", "CHC-03", 31.0, 1.1, 340, True),
        ("CHC-01", "CHC-03", 50.0, 1.5, 360, True),
        # CHC to PHCs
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
        fwd_id = f"{u}->{v}"
        rev_id = f"{v}->{u}"
        is_closed = closed_road in (fwd_id, rev_id)
        edges.append(
            RoadEdge(
                id=fwd_id,
                from_id=u,
                to_id=v,
                distance_km=dist,
                transit_hours=hrs,
                vehicle_capacity=cap,
                cold_chain_capable=cc,
                is_closed=is_closed,
            )
        )
        edges.append(
            RoadEdge(
                id=rev_id,
                from_id=v,
                to_id=u,
                distance_km=dist,
                transit_hours=hrs,
                vehicle_capacity=cap,
                cold_chain_capable=cc,
                is_closed=is_closed,
            )
        )
    return edges


def build_medicines() -> List[Medicine]:
    """25 essential district medicines with VEN tags, costs, shelf lives, and cold-chain flags."""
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
    return [
        Medicine(
            id=m[0],
            name=m[1],
            brief_alias=m[2],
            category=m[3],
            ven=m[4],
            unit_cost_inr=m[5],
            shelf_life_days=m[6],
            lead_time_days=m[7],
            cold_chain=m[8],
            patients_per_unit=m[9],
            surge_profile=m[10],
        )
        for m in specs
    ]


def generate_raw_consumption_history(
    facilities: List[Facility],
    medicines: List[Medicine],
) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """
    Generate 365 days of daily consumption per (facility, medicine) with:
    - Weekly OPD seasonality
    - Monsoon & winter respiratory surges
    - Random seeded noise
    - Injected raw anomalies (caught later by Data-Quality Guard)
    """
    rng = np.random.default_rng(SEED)
    start_date = REFERENCE_DATE - timedelta(days=HISTORY_DAYS - 1)
    dates = [start_date + timedelta(days=i) for i in range(HISTORY_DAYS)]

    # Base daily demand multipliers by facility type
    fac_scale = {
        "DH-01": 4.2,
        "CHC-01": 1.9,
        "CHC-02": 1.6,
        "CHC-03": 1.5,
        "PHC-01": 0.9,
        "PHC-02": 0.85,
        "PHC-03": 0.75,
        "PHC-04": 0.7,
        "PHC-05": 0.95,
        "PHC-06": 0.8,
    }
    med_base = {
        "MED-01": 10.0, "MED-02": 6.5, "MED-03": 9.5, "MED-04": 2.4, "MED-05": 1.6,
        "MED-06": 5.2, "MED-07": 2.0, "MED-08": 0.8, "MED-09": 3.0, "MED-10": 4.2,
        "MED-11": 2.8, "MED-12": 2.2, "MED-13": 3.5, "MED-14": 2.1, "MED-15": 4.8,
        "MED-16": 3.9, "MED-17": 6.2, "MED-18": 4.5, "MED-19": 3.6, "MED-20": 4.0,
        "MED-21": 1.2, "MED-22": 1.8, "MED-23": 2.5, "MED-24": 5.5, "MED-25": 2.6,
    }
    dow_weights = [1.18, 1.14, 1.05, 1.00, 1.04, 1.12, 0.47]  # Mon..Sun

    rows: List[Dict[str, Any]] = []
    for fac in facilities:
        f_scale = fac_scale[fac.id]
        for med in medicines:
            base = med_base[med.id] * f_scale
            for idx, d in enumerate(dates):
                m = d.month
                dow = dow_weights[d.weekday()]
                seasonal = 1.0
                if med.surge_profile == "monsoon" and m in (7, 8, 9):
                    seasonal = 1.48
                elif med.surge_profile == "dengue" and m in (8, 9, 10):
                    seasonal = 1.42
                elif med.surge_profile == "respiratory" and m in (11, 12, 1):
                    seasonal = 1.34
                elif m in (11, 12, 1):
                    seasonal = 1.08

                mean_val = max(0.3, base * dow * seasonal)
                qty = int(max(0, round(rng.normal(mean_val, max(0.6, 0.18 * mean_val)))))
                rows.append(
                    {
                        "date": d.isoformat(),
                        "facility_id": fac.id,
                        "medicine_id": med.id,
                        "consumed_units": qty,
                    }
                )

    df = pd.DataFrame(rows)

    # Inject raw anomalies for the Data-Quality Guard to detect & quarantine
    raw_anomalies: List[Dict[str, Any]] = [
        {
            "id": "ANOM-CON-01",
            "date": (REFERENCE_DATE - timedelta(days=3)).isoformat(),
            "facility_id": "PHC-05",
            "medicine_id": "MED-01",
            "value": 980,  # Impossible ~45x spike due to extra zero typo
        },
        {
            "id": "ANOM-CON-02",
            "date": (REFERENCE_DATE - timedelta(days=5)).isoformat(),
            "facility_id": "PHC-02",
            "medicine_id": "MED-03",
            "value": -18,  # Impossible negative consumption
        },
    ]
    for anom in raw_anomalies:
        mask = (
            (df["date"] == anom["date"])
            & (df["facility_id"] == anom["facility_id"])
            & (df["medicine_id"] == anom["medicine_id"])
        )
        df.loc[mask, "consumed_units"] = anom["value"]

    return df, raw_anomalies


def generate_batch_inventory(
    facilities: List[Facility],
    medicines: List[Medicine],
    consumption_df: pd.DataFrame,
    scenario: str = "Normal",
) -> List[BatchRecord]:
    """
    Generate seeded batch-level inventory with realistic shortages, surpluses,
    near-expiry batches, and injected inventory anomalies.
    In 'Brief Demo', enforces the exact hackathon brief numbers.
    """
    rng = np.random.default_rng(SEED + 101)
    recent_means = (
        consumption_df[consumption_df["consumed_units"] >= 0]
        .groupby(["facility_id", "medicine_id"])["consumed_units"]
        .mean()
        .to_dict()
    )

    batches: List[BatchRecord] = []

    if scenario == "Brief Demo":
        # Exact brief numbers:
        # Medicine X: A=5, B=100, C=20 (A runs out in 4 days; part of B's X stock near expiry)
        # Medicine Y: A=80, B=10, C=15
        # Medicine Z: A=20, B=15, C=120
        brief_matrix = {
            "MED-01": {"CHC-01": [(5, 160)], "CHC-02": [(35, 10), (65, 140)], "CHC-03": [(20, 120)]},
            "MED-02": {"CHC-01": [(30, 14), (50, 160)], "CHC-02": [(10, 120)], "CHC-03": [(15, 110)]},
            "MED-03": {"CHC-01": [(20, 130)], "CHC-02": [(15, 115)], "CHC-03": [(40, 11), (80, 150)]},
        }
        med_map = {m.id: m for m in medicines}
        for med_id, fac_dict in brief_matrix.items():
            med = med_map[med_id]
            for fac_id, batch_specs in fac_dict.items():
                for idx, (qty, dte) in enumerate(batch_specs, start=1):
                    exp_date = REFERENCE_DATE + timedelta(days=dte)
                    mfg_date = exp_date - timedelta(days=med.shelf_life_days)
                    batches.append(
                        BatchRecord(
                            batch_id=f"BRIEF-{med_id}-{fac_id}-B{idx}",
                            facility_id=fac_id,
                            medicine_id=med_id,
                            quantity=qty,
                            mfg_date=mfg_date.isoformat(),
                            expiry_date=exp_date.isoformat(),
                            days_to_expiry=dte,
                            unit_cost_inr=med.unit_cost_inr,
                        )
                    )
        # Keep remaining facilities & medicines adequately stocked so Brief Demo focuses cleanly
        for fac in facilities:
            for med in medicines:
                if med.id in brief_matrix and fac.id in brief_matrix[med.id]:
                    continue
                elif med.id in brief_matrix:
                    # DH-01 and PHCs are healthy (20d cover) so A<->B<->C near-expiry lateral transfers shine
                    avg_d = max(1.0, recent_means.get((fac.id, med.id), 2.0))
                    qty = max(10, int(round(avg_d * 20)))
                    dte = 130
                else:
                    avg_d = max(1.0, recent_means.get((fac.id, med.id), 3.0))
                    qty = int(round(avg_d * 24))
                    dte = int(rng.integers(90, 220))
                exp_date = REFERENCE_DATE + timedelta(days=dte)
                mfg_date = exp_date - timedelta(days=med.shelf_life_days)
                batches.append(
                    BatchRecord(
                        batch_id=f"B-{fac.id}-{med.id}-1",
                        facility_id=fac.id,
                        medicine_id=med.id,
                        quantity=qty,
                        mfg_date=mfg_date.isoformat(),
                        expiry_date=exp_date.isoformat(),
                        days_to_expiry=dte,
                        unit_cost_inr=med.unit_cost_inr,
                    )
                )
        return batches

    # Standard network scenarios ("Normal", "Dengue outbreak", "Road closure", "Supplier delay")
    # Intentional realistic imbalances so transfers + procurement + FEFO all trigger visibly!
    critical_shortage_pairs = {
        ("CHC-01", "MED-01"): 3.2,   # Paracetamol low at Sinnar CHC
        ("PHC-02", "MED-03"): 2.8,   # ORS critical at Ghoti PHC
        ("PHC-03", "MED-08"): 3.0,   # Anti-snake venom critical at Peint Tribal PHC
        ("CHC-03", "MED-04"): 4.0,   # Insulin low at Trimbak CHC
        ("PHC-01", "MED-19"): 3.5,   # Dextrose IV low at Ozar PHC
        ("PHC-04", "MED-20"): 2.5,   # Ringer's Lactate low at Surgana Remote PHC
        ("PHC-06", "MED-02"): 4.2,   # Amoxicillin low at Kalwan PHC
        ("CHC-02", "MED-05"): 4.5,   # Oxytocin low at Igatpuri CHC
        ("PHC-03", "MED-12"): 3.8,   # Artesunate low at Peint PHC
    }

    surplus_with_near_expiry_pairs = {
        ("CHC-02", "MED-01"): (34.0, 12),  # Excess Paracetamol, part near expiry (12d)
        ("DH-01", "MED-03"): (28.0, 14),   # Excess ORS at Hub, part near expiry (14d)
        ("CHC-01", "MED-04"): (26.0, 11),  # Excess Insulin at Sinnar, part near expiry
        ("DH-01", "MED-08"): (30.0, 15),   # Excess Anti-Snake Venom at Hub
        ("CHC-03", "MED-19"): (32.0, 13),  # Excess Dextrose at Trimbak
        ("DH-01", "MED-20"): (28.0, 16),   # Excess Ringer's Lactate at Hub
        ("PHC-05", "MED-02"): (36.0, 11),  # Excess Amoxicillin at Dindori
        ("DH-01", "MED-05"): (26.0, 14),   # Excess Oxytocin at Hub
        ("CHC-01", "MED-12"): (30.0, 12),  # Excess Artesunate at Sinnar
        ("PHC-01", "MED-24"): (48.0, 9),   # Cetirizine overstocked + expiring soon (FEFO/return test)
    }

    for fac in facilities:
        for med in medicines:
            # Skip cold-chain stock at non-cold-chain PHCs (or minimal emergency non-cold)
            if med.cold_chain and not fac.cold_chain_capable:
                continue

            avg_d = max(1.0, float(recent_means.get((fac.id, med.id), 3.0)))
            key = (fac.id, med.id)

            if key in critical_shortage_pairs:
                cover_days = critical_shortage_pairs[key]
                total_qty = max(2, int(round(avg_d * cover_days)))
                dte = int(rng.integers(75, 160))
                exp_date = REFERENCE_DATE + timedelta(days=dte)
                mfg_date = exp_date - timedelta(days=med.shelf_life_days)
                batches.append(
                    BatchRecord(
                        batch_id=f"B-{fac.id}-{med.id}-01",
                        facility_id=fac.id,
                        medicine_id=med.id,
                        quantity=total_qty,
                        mfg_date=mfg_date.isoformat(),
                        expiry_date=exp_date.isoformat(),
                        days_to_expiry=dte,
                        unit_cost_inr=med.unit_cost_inr,
                    )
                )
            elif key in surplus_with_near_expiry_pairs:
                cover_days, near_dte = surplus_with_near_expiry_pairs[key]
                total_qty = max(25, int(round(avg_d * cover_days)))
                near_qty = max(10, int(round(total_qty * 0.42)))
                fresh_qty = total_qty - near_qty

                # Near-expiry batch
                exp1 = REFERENCE_DATE + timedelta(days=near_dte)
                mfg1 = exp1 - timedelta(days=med.shelf_life_days)
                batches.append(
                    BatchRecord(
                        batch_id=f"B-{fac.id}-{med.id}-EXP",
                        facility_id=fac.id,
                        medicine_id=med.id,
                        quantity=near_qty,
                        mfg_date=mfg1.isoformat(),
                        expiry_date=exp1.isoformat(),
                        days_to_expiry=near_dte,
                        unit_cost_inr=med.unit_cost_inr,
                    )
                )
                # Fresh batch
                fresh_dte = int(rng.integers(120, 240))
                exp2 = REFERENCE_DATE + timedelta(days=fresh_dte)
                mfg2 = exp2 - timedelta(days=med.shelf_life_days)
                batches.append(
                    BatchRecord(
                        batch_id=f"B-{fac.id}-{med.id}-FR",
                        facility_id=fac.id,
                        medicine_id=med.id,
                        quantity=fresh_qty,
                        mfg_date=mfg2.isoformat(),
                        expiry_date=exp2.isoformat(),
                        days_to_expiry=fresh_dte,
                        unit_cost_inr=med.unit_cost_inr,
                    )
                )
            else:
                if med.id in ("MED-07", "MED-11", "MED-21"):
                    # District-wide tight vendor supply: peers hold only ~7.5-9.5d, forcing procurement orders
                    cover_days = float(rng.uniform(7.5, 9.5))
                    if fac.id in ("CHC-03", "PHC-02", "PHC-05") and med.id in ("MED-07", "MED-11"):
                        cover_days = float(rng.uniform(3.2, 4.8))
                else:
                    cover_days = float(rng.uniform(14.0, 32.0))
                    if fac.facility_type == "DH":
                        cover_days = float(rng.uniform(20.0, 38.0))
                total_qty = max(6, int(round(avg_d * cover_days)))
                b1 = int(round(total_qty * 0.45))
                b2 = total_qty - b1
                dte1 = int(rng.integers(45, 110))
                dte2 = int(rng.integers(140, 260))
                for idx, (q, dte) in enumerate([(b1, dte1), (b2, dte2)], start=1):
                    if q <= 0:
                        continue
                    exp_d = REFERENCE_DATE + timedelta(days=dte)
                    mfg_d = exp_d - timedelta(days=med.shelf_life_days)
                    batches.append(
                        BatchRecord(
                            batch_id=f"B-{fac.id}-{med.id}-0{idx}",
                            facility_id=fac.id,
                            medicine_id=med.id,
                            quantity=q,
                            mfg_date=mfg_d.isoformat(),
                            expiry_date=exp_d.isoformat(),
                            days_to_expiry=dte,
                            unit_cost_inr=med.unit_cost_inr,
                        )
                    )

    # Inject corrupt batch records caught by Data-Quality Guard
    batches.append(
        BatchRecord(
            batch_id="B-ERR-NEG-01",
            facility_id="PHC-02",
            medicine_id="MED-06",
            quantity=-14,
            mfg_date=(REFERENCE_DATE - timedelta(days=60)).isoformat(),
            expiry_date=(REFERENCE_DATE + timedelta(days=180)).isoformat(),
            days_to_expiry=180,
            unit_cost_inr=18.0,
        )
    )
    batches.append(
        BatchRecord(
            batch_id="B-ERR-DATE-02",
            facility_id="CHC-01",
            medicine_id="MED-10",
            quantity=45,
            mfg_date=(REFERENCE_DATE + timedelta(days=20)).isoformat(),  # mfg after expiry!
            expiry_date=(REFERENCE_DATE - timedelta(days=10)).isoformat(),
            days_to_expiry=-10,
            unit_cost_inr=52.0,
        )
    )
    return batches
