"""Unit tests for probabilistic demand forecasting & backtest metrics."""
from app.data_generator import (
    build_facilities,
    build_medicines,
    generate_batch_inventory,
    generate_raw_consumption_history,
)
from app.data_quality import run_data_quality_guard
from app.forecasting import compute_stockout_risks


def test_forecasting_backtest_and_brief_demo():
    facilities = build_facilities()
    medicines = build_medicines()
    raw_df, _ = generate_raw_consumption_history(facilities, medicines)
    batches = generate_batch_inventory(facilities, medicines, raw_df, scenario="Brief Demo")
    clean_batches, clean_df, _ = run_data_quality_guard(batches, raw_df)

    risks = compute_stockout_risks(
        facilities=facilities,
        medicines=medicines,
        clean_batches=clean_batches,
        clean_consumption_df=clean_df,
        scenario="Brief Demo",
    )
    assert len(risks) > 0

    # Verify Brief Demo Facility A (CHC-01) runs out of Medicine X (MED-01) in 4 days
    fac_a_med_x = next(
        r for r in risks if r.facility_id == "CHC-01" and r.medicine_id == "MED-01"
    )
    assert fac_a_med_x.current_usable_stock == 5
    assert 3.5 <= fac_a_med_x.days_of_supply <= 4.5
    assert fac_a_med_x.prob_stockout_7d > 0.5
    assert len(fac_a_med_x.forecast_series) == 30

    # Verify prediction intervals are monotonic and backtest MAPE/WAPE populated
    for pt in fac_a_med_x.forecast_series:
        assert pt.lower_95 <= pt.lower_80 <= pt.predicted <= pt.upper_80 <= pt.upper_95
    assert 0.0 < fac_a_med_x.backtest_wape < 60.0
    assert 0.0 < fac_a_med_x.backtest_mape < 80.0
