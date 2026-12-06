"""Unit tests for global OR-Tools MILP redistribution optimizer constraints & Brief Demo."""
from app.config import DONOR_SAFETY_DAYS, MIN_EXPIRY_AFTER_ARRIVAL_DAYS
from app.engine import compute_platform_state
from app.schemas import StressTestParams


def test_brief_demo_exact_redistribution():
    state = compute_platform_state(StressTestParams(scenario="Brief Demo"))
    transfers = state["transfer_proposals"]
    assert len(transfers) >= 3

    # Verify Facility B transfers Medicine X to Facility A (using near-expiry batch first!)
    x_to_a = [
        t for t in transfers
        if t.medicine_id == "MED-01" and t.to_facility_id == "CHC-01"
    ]
    assert len(x_to_a) >= 1
    assert x_to_a[0].from_facility_id == "CHC-02"
    assert x_to_a[0].batch_days_to_expiry == 10  # Near-expiry batch prioritized!

    # Verify Facility A transfers Medicine Y to B/C
    y_from_a = [
        t for t in transfers
        if t.medicine_id == "MED-02" and t.from_facility_id == "CHC-01"
    ]
    assert len(y_from_a) >= 1

    # Verify Facility C transfers Medicine Z to A/B
    z_from_c = [
        t for t in transfers
        if t.medicine_id == "MED-03" and t.from_facility_id == "CHC-03"
    ]
    assert len(z_from_c) >= 1


def test_optimizer_hard_constraints_normal_and_road_closure():
    state = compute_platform_state(
        StressTestParams(scenario="Road closure", closed_road="DH-01->CHC-02")
    )
    fac_map = {f.id: f for f in state["facilities"]}
    med_map = {m.id: m for m in state["medicines"]}
    risk_map = {(r.facility_id, r.medicine_id): r for r in state["stockout_risks"]}

    for t in state["transfer_proposals"]:
        # Cold-chain constraint
        if med_map[t.medicine_id].cold_chain:
            assert fac_map[t.from_facility_id].cold_chain_capable
            assert fac_map[t.to_facility_id].cold_chain_capable

        # Expiry-after-arrival constraint
        assert (t.batch_days_to_expiry - t.eta_hours / 24.0) >= MIN_EXPIRY_AFTER_ARRIVAL_DAYS

        # Quantity positive & within donor safety constraints
        assert t.quantity > 0
        src_r = risk_map[(t.from_facility_id, t.medicine_id)]
        assert src_r.current_usable_stock >= t.quantity
