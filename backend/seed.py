"""Seed & prewarm script for MediFlow AI SQLite store and ML/OR-Tools pipeline."""
from __future__ import annotations

from app.config import SCENARIO_PRESETS
from app.db import init_db, reset_decisions
from app.engine import compute_platform_state
from app.schemas import StressTestParams


def main() -> None:
    init_db()
    reset_decisions()
    for name, preset in SCENARIO_PRESETS.items():
        state = compute_platform_state(
            StressTestParams(
                scenario=name,
                demand_surge_pct=preset["demand_surge_pct"],
                supplier_delay_days=preset["supplier_delay_days"],
                closed_road=preset["closed_road"],
                budget_cap_inr=preset["budget_cap_inr"],
            )
        )
        print(
            f"[Seeded] Scenario='{name}': {state['headline']} | "
            f"Transfers={len(state['transfer_proposals'])}, POs={len(state['procurement_plan'])}, "
            f"AvoidedStockoutDays={state['counterfactual'].stockout_days_avoided}"
        )


if __name__ == "__main__":
    main()
