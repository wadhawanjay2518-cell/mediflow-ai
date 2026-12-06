"""Configuration, constants, and scenario presets for MediFlow AI."""
from __future__ import annotations

from datetime import date
from typing import Dict, Any

SEED = 42
REFERENCE_DATE = date(2026, 12, 6)
HISTORY_DAYS = 365
FORECAST_HORIZON_DAYS = 30
BACKTEST_DAYS = 30

# Equity & Priority weights (transparently exposed in UI and API)
VEN_WEIGHTS: Dict[str, float] = {
    "V": 10.0,  # Vital
    "E": 4.0,   # Essential
    "N": 1.0,   # Non-essential
}

# Z-scores corresponding to target service levels: V=99%, E=95%, N=90%
VEN_SERVICE_LEVELS: Dict[str, Dict[str, float]] = {
    "V": {"service_level": 0.99, "z_score": 2.326},
    "E": {"service_level": 0.95, "z_score": 1.645},
    "N": {"service_level": 0.90, "z_score": 1.282},
}

DONOR_SAFETY_DAYS = 7.0
MIN_EXPIRY_AFTER_ARRIVAL_DAYS = 7
NEAR_EXPIRY_WINDOW_DAYS = 30
DEFAULT_BUDGET_CAP_INR = 650_000.0
TRANSPORT_COST_PER_KM_UNIT = 0.08
HANDLING_COST_PER_UNIT = 1.5

SCENARIO_PRESETS: Dict[str, Dict[str, Any]] = {
    "Normal": {
        "name": "Normal",
        "description": "Baseline district operations with seasonal winter demand and routine batch ageing.",
        "demand_surge_pct": 0.0,
        "supplier_delay_days": 0,
        "closed_road": None,
        "budget_cap_inr": DEFAULT_BUDGET_CAP_INR,
    },
    "Dengue outbreak": {
        "name": "Dengue outbreak",
        "description": "Acute vector-borne surge (+85% demand on ORS, Paracetamol, IV fluids, and antipyretics across CHCs/PHCs).",
        "demand_surge_pct": 85.0,
        "supplier_delay_days": 2,
        "closed_road": None,
        "budget_cap_inr": DEFAULT_BUDGET_CAP_INR,
    },
    "Road closure": {
        "name": "Road closure",
        "description": "Landslide blocks the DH-01 to CHC-02 (Igatpuri) highway corridor, forcing inter-CHC & PHC rerouting.",
        "demand_surge_pct": 10.0,
        "supplier_delay_days": 1,
        "closed_road": "DH-01->CHC-02",
        "budget_cap_inr": DEFAULT_BUDGET_CAP_INR,
    },
    "Supplier delay": {
        "name": "Supplier delay",
        "description": "State depot shipment delayed by +9 days; internal transfers must bridge immediate lead-time gaps.",
        "demand_surge_pct": 15.0,
        "supplier_delay_days": 9,
        "closed_road": None,
        "budget_cap_inr": DEFAULT_BUDGET_CAP_INR,
    },
    "Brief Demo": {
        "name": "Brief Demo",
        "description": "Exact hackathon brief scenario: Med X (A=5, B=100, C=20), Med Y (A=80, B=10, C=15), Med Z (A=20, B=15, C=120). Facility A runs out of X in 4 days; part of B's X stock is near expiry.",
        "demand_surge_pct": 0.0,
        "supplier_delay_days": 0,
        "closed_road": None,
        "budget_cap_inr": DEFAULT_BUDGET_CAP_INR,
    },
}
