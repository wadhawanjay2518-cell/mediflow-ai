"""Data-Quality Guard: detects and quarantines corrupt inventory and consumption records."""
from __future__ import annotations

from typing import List, Tuple
import numpy as np
import pandas as pd

from .config import REFERENCE_DATE
from .schemas import BatchRecord, DataQualityAnomaly


def run_data_quality_guard(
    batches: List[BatchRecord],
    consumption_df: pd.DataFrame,
) -> Tuple[List[BatchRecord], pd.DataFrame, List[DataQualityAnomaly]]:
    """
    Validate batch inventory and daily consumption before forecasting/optimization.
    Flags:
      1. Negative batch quantity
      2. Manufacturing date >= expiry date or already-expired batch (days_to_expiry <= 0)
      3. Negative daily consumption
      4. Extreme consumption spikes (> 8x facility-medicine median AND > 50 units)
    Returns (clean_batches, clean_consumption_df, anomalies).
    """
    anomalies: List[DataQualityAnomaly] = []
    clean_batches: List[BatchRecord] = []

    for b in batches:
        if b.quantity < 0:
            anomalies.append(
                DataQualityAnomaly(
                    id=f"DQ-{b.batch_id}",
                    record_type="batch_inventory",
                    facility_id=b.facility_id,
                    medicine_id=b.medicine_id,
                    batch_id=b.batch_id,
                    observed_value=f"{b.quantity} units",
                    expected_range=">= 0 units",
                    rule_triggered="NEGATIVE_STOCK_GUARD",
                    severity="HIGH",
                    status="quarantined",
                    detected_at=REFERENCE_DATE.isoformat(),
                )
            )
            continue

        if b.mfg_date >= b.expiry_date or b.days_to_expiry <= 0:
            anomalies.append(
                DataQualityAnomaly(
                    id=f"DQ-{b.batch_id}",
                    record_type="batch_inventory",
                    facility_id=b.facility_id,
                    medicine_id=b.medicine_id,
                    batch_id=b.batch_id,
                    observed_value=f"mfg={b.mfg_date}, exp={b.expiry_date} ({b.days_to_expiry}d)",
                    expected_range="mfg_date < expiry_date and days_to_expiry > 0",
                    rule_triggered="INVALID_OR_EXPIRED_BATCH_DATE",
                    severity="HIGH",
                    status="quarantined",
                    detected_at=REFERENCE_DATE.isoformat(),
                )
            )
            continue

        clean_batches.append(b)

    df = consumption_df.copy()
    medians = (
        df[df["consumed_units"] >= 0]
        .groupby(["facility_id", "medicine_id"])["consumed_units"]
        .median()
        .to_dict()
    )

    drop_indices = []
    for idx, row in df.iterrows():
        val = float(row["consumed_units"])
        fac_id = str(row["facility_id"])
        med_id = str(row["medicine_id"])
        med_baseline = max(1.0, float(medians.get((fac_id, med_id), 3.0)))

        if val < 0:
            anomalies.append(
                DataQualityAnomaly(
                    id=f"DQ-CON-{fac_id}-{med_id}-{row['date']}",
                    record_type="daily_consumption",
                    facility_id=fac_id,
                    medicine_id=med_id,
                    observed_value=f"{int(val)} units on {row['date']}",
                    expected_range=">= 0 units/day",
                    rule_triggered="NEGATIVE_CONSUMPTION_GUARD",
                    severity="HIGH",
                    status="quarantined",
                    detected_at=REFERENCE_DATE.isoformat(),
                )
            )
            drop_indices.append(idx)
        elif val > max(50.0, 8.0 * med_baseline):
            anomalies.append(
                DataQualityAnomaly(
                    id=f"DQ-SPIKE-{fac_id}-{med_id}-{row['date']}",
                    record_type="daily_consumption",
                    facility_id=fac_id,
                    medicine_id=med_id,
                    observed_value=f"{int(val)} units on {row['date']} (median {med_baseline:.1f})",
                    expected_range=f"<= {max(50.0, 8.0 * med_baseline):.0f} units/day",
                    rule_triggered="IMPOSSIBLE_SPIKE_MAD_GUARD",
                    severity="MEDIUM",
                    status="quarantined",
                    detected_at=REFERENCE_DATE.isoformat(),
                )
            )
            # Impute with local median after quarantining raw anomaly
            df.at[idx, "consumed_units"] = int(round(med_baseline))

    if drop_indices:
        for idx in drop_indices:
            fac_id = str(df.at[idx, "facility_id"])
            med_id = str(df.at[idx, "medicine_id"])
            df.at[idx, "consumed_units"] = int(round(medians.get((fac_id, med_id), 2.0)))

    return clean_batches, df, anomalies
