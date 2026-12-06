"""Unit tests for Data-Quality Guard and Ask MediFlow Copilot tool-calling."""
from app.copilot import answer_copilot_question
from app.data_generator import build_facilities, build_medicines, generate_batch_inventory, generate_raw_consumption_history
from app.data_quality import run_data_quality_guard
from app.schemas import CopilotRequest


def test_data_quality_guard_catches_injected_anomalies():
    facilities = build_facilities()
    medicines = build_medicines()
    raw_df, _ = generate_raw_consumption_history(facilities, medicines)
    raw_batches = generate_batch_inventory(facilities, medicines, raw_df, scenario="Normal")

    clean_batches, clean_df, anomalies = run_data_quality_guard(raw_batches, raw_df)
    rules = {a.rule_triggered for a in anomalies}

    assert "NEGATIVE_STOCK_GUARD" in rules
    assert "INVALID_OR_EXPIRED_BATCH_DATE" in rules
    assert "NEGATIVE_CONSUMPTION_GUARD" in rules
    assert "IMPOSSIBLE_SPIKE_MAD_GUARD" in rules
    assert all(b.quantity >= 0 and b.days_to_expiry > 0 for b in clean_batches)
    assert (clean_df["consumed_units"] >= 0).all()


def test_copilot_grounded_tool_calling():
    resp1 = answer_copilot_question(
        CopilotRequest(question="Which PHCs will run out of ORS before Friday?", scenario="Normal")
    )
    assert len(resp1.tool_calls) >= 1
    assert resp1.tool_calls[0].tool_name == "get_forecast"
    assert "PHC" in resp1.answer or "Ghoti" in resp1.answer
    assert len(resp1.calculation_steps) >= 1

    resp2 = answer_copilot_question(
        CopilotRequest(question="What if the road to CHC-2 closes?", scenario="Normal")
    )
    assert resp2.tool_calls[0].tool_name == "simulate_road_closure_reoptimize"
    assert "DH-01->CHC-02" in resp2.answer
