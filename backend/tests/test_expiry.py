"""Unit tests for batch-level FEFO expiry waste simulation."""
from datetime import timedelta
from app.config import REFERENCE_DATE
from app.data_generator import build_facilities, build_medicines, generate_raw_consumption_history, generate_batch_inventory
from app.data_quality import run_data_quality_guard
from app.expiry import simulate_fefo_expiry
from app.forecasting import compute_stockout_risks
from app.schemas import BatchRecord


def test_fefo_consumes_earliest_batch_first():
    facilities = build_facilities()
    medicines = build_medicines()
    raw_df, _ = generate_raw_consumption_history(facilities, medicines)
    batches = generate_batch_inventory(facilities, medicines, raw_df, scenario="Brief Demo")
    clean_batches, clean_df, _ = run_data_quality_guard(batches, raw_df)
    risks = compute_stockout_risks(facilities, medicines, clean_batches, clean_df, scenario="Brief Demo")

    expiry_risks = simulate_fefo_expiry(clean_batches, risks, facilities, medicines)

    # In Brief Demo, Facility B (CHC-02) has 35 units of Med X expiring in 10d at ~2.0/day
    # FEFO should consume ~20 units before day 10 and project ~15 wasted units unless transferred
    b_near_exp = next(
        e for e in expiry_risks if e.batch_id == "BRIEF-MED-01-CHC-02-B1"
    )
    assert b_near_exp.days_to_expiry == 10
    assert b_near_exp.fefo_consumed_before_expiry >= 15
    assert b_near_exp.projected_wasted_units > 0
    assert b_near_exp.recommended_action == "Transfer"


def test_fefo_healthy_batch_no_waste():
    facilities = [build_facilities()[0]]
    medicines = [build_medicines()[0]]
    raw_df, _ = generate_raw_consumption_history(build_facilities(), build_medicines())
    small_batch = [
        BatchRecord(
            batch_id="TEST-HEALTHY-1",
            facility_id="DH-01",
            medicine_id="MED-01",
            quantity=20,
            mfg_date=(REFERENCE_DATE - timedelta(days=30)).isoformat(),
            expiry_date=(REFERENCE_DATE + timedelta(days=90)).isoformat(),
            days_to_expiry=90,
            unit_cost_inr=12.0,
        )
    ]
    risks = compute_stockout_risks(facilities, medicines, small_batch, raw_df, scenario="Normal")
    expiry_risks = simulate_fefo_expiry(small_batch, risks, facilities, medicines)
    assert len(expiry_risks) == 1
    assert expiry_risks[0].projected_wasted_units == 0
    assert expiry_risks[0].recommended_action == "Healthy"
