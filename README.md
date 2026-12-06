# MediFlow AI — Proactive Medicine Supply Intelligence Platform

**MediFlow AI** is an explainable, human-in-the-loop medicine supply intelligence platform built for a simulated Indian district health network (**Nashik Rural District**: 1 District Hospital hub, 3 CHCs, 6 PHCs, 25 essential medicines). It predicts stockouts before they occur, simulates batch-level FEFO expiry waste, solves global inter-facility redistribution via Google OR-Tools MILP, plans budget-aware procurement, and explains every recommendation with grounded numbers.

> **Disclaimer:** Uses **100% simulated data** (`seed=42`). No physical actions are automated; every transfer and procurement recommendation is an auditable proposal requiring authorised personnel sign-off.

---

## 1. Problem-to-Feature Mapping

| Healthcare Supply Challenge | MediFlow AI Capability | Technical Engine |
|---|---|---|
| Facilities run out of vital meds unexpectedly | **Predictive Stockout Intelligence** | Seasonal Holt-Winters ETS (`statsmodels`) + `scikit-learn` GradientBoosting fallback, 80%/95% intervals, 7d/14d stockout probabilities, 30d backtest WAPE/MAPE |
| Near-expiry stock spoils at overstocked centres | **Expiry Intelligence (FEFO)** | Day-by-day batch FEFO drawdown scoring (`expiry_risk_score`, ₹ at risk) with `Transfer` / `Prioritise Dispensing` / `Return to Supplier` actions |
| Greedy ad-hoc transfers break cold-chain or starve donors | **Smart Global Redistribution** | Global MILP (`OR-Tools CBC`) enforcing donor safety floor, expiry-after-arrival ($\ge 7\text{d}$), vehicle cap, cold-chain, road closures, and VEN × Equity weights |
| Late orders leave lead-time gaps & budget overruns | **Proactive Procurement Planner** | Service-level $z$-score safety stock ($99\%$ V / $95\%$ E / $90\%$ N), Reorder Point, budget cap knapsack allocation, and transfer-bridge flags |
| Black-box AI recommendations lack clinical trust | **AI Decision Intelligence + Trust Layer** | 5-part grounded rationale (cause, impact, action, rejected alternatives, inaction risk), Approve/Edit/Reject queue, SQLite audit log, Data-Quality Guard |
| Hard to quantify proactive vs reactive value | **30-Day Counterfactual Simulator** | Side-by-side 30d simulation quantifying stockout-days avoided, patients protected, ₹ waste saved, and fill-rate lift |
| Officers need rapid scenario stress-testing & Q&A | **Risk Radar, Stress Test & Copilot** | Interactive Leaflet network map, live demand/delay/road-closure sliders, tool-calling Copilot with `Show calculation`, and one-click PDF export |

---

## 2. System Architecture

```mermaid
flowchart LR
    SIM["Seeded District Simulator<br/>(10 Facilities · 25 Meds · 365d · Batches)"] --> GUARD["Data-Quality Guard<br/>(Negative Stock & MAD Spike Quarantine)"]
    GUARD --> FC["Forecasting Engine<br/>(Holt-Winters ETS + GBR + 30d Backtest)"]
    GUARD --> FEFO["FEFO Expiry Simulator<br/>(Batch Waste & Risk Score)"]
    FC --> OPT["Global MILP Optimizer<br/>(Google OR-Tools CBC)"]
    FEFO --> OPT
    FC --> PROC["Procurement Planner<br/>(z-Score Safety Stock + ROP + Budget Cap)"]
    OPT --> PROC
    OPT --> CF["30-Day Counterfactual Simulator<br/>(Reactive vs MediFlow Plan)"]
    PROC --> CF
    OPT --> EXP["Grounded Explainer & Copilot<br/>(Deterministic Tools + Optional Gemini API)"]
    EXP --> UI["React + Vite + Tailwind + Leaflet + Recharts UI"]
    UI --> TRUST["SQLite Trust Layer<br/>(Approvals · Audit Trail · PDF Proposal)"]
```

---

## 3. Quick Start (One Command)

### Option A: `make demo`
```bash
cd mediflow-ai
make demo
```

### Option B: `npm run demo`
```bash
cd mediflow-ai
npm run demo
```

Both commands seed the SQLite database across all 5 scenarios (`Normal`, `Dengue outbreak`, `Road closure`, `Supplier delay`, `Brief Demo`) and start:
- **FastAPI Backend**: `http://127.0.0.1:8000` (Swagger docs at `/docs`)
- **React Vite Frontend**: `http://localhost:5173`

Optional Gemini Copilot enhancement:
```bash
export GEMINI_API_KEY="your-key-here"
npm run demo
```
*(If `GEMINI_API_KEY` is unset, MediFlow AI automatically uses its deterministic grounded tool-calling engine so the demo never breaks.)*

### Run Unit Tests
```bash
make test
# or: cd backend && .venv/bin/python -m pytest -v
```

---

## 4. Model Metrics & Assumptions

### Forecasting & Backtest Metrics
- **Backtest Protocol**: Last 30 days of the 365-day simulated history held out across all `facility × medicine` series.
- **Metrics Reported**: Weighted Absolute Percentage Error (**WAPE**) and Mean Absolute Percentage Error (**MAPE**) per series and district-wide average (typically ~14–18% WAPE on noisy daily PHC OPD consumption).
- **Stockout Probability**: Derived analytically from cumulative normal horizon demand variance ($\sigma_h = \sigma_{\text{resid}}\sqrt{h}$) against current non-quarantined usable stock.

### Optimization & Equity Assumptions
- **VEN Weights**: Vital (`V`) = `10.0×` ($99\%$ SL, $z=2.33$), Essential (`E`) = `4.0×` ($95\%$ SL, $z=1.65$), Non-essential (`N`) = `1.0×` ($90\%$ SL, $z=1.28$).
- **Facility Equity Weights**: Remote/tribal PHCs (e.g., `PHC-04` Surgana `1.60×`, `PHC-03` Peint `1.55×`) are weighted higher than the urban hub (`DH-01` `1.00×`).
- **Safety & Shelf-Life Guardrails**: Donors retain at least `7.0` days of forecasted cover on healthy stock (relaxed only for near-expiry units projected to waste locally); transferred batches must retain $\ge 7$ days shelf life upon arrival.
- **Cold-Chain Routing**: `Regular Insulin`, `Oxytocin`, `Anti-Snake Venom`, and `TT/OPV Vaccine` only traverse cold-chain-capable corridors and facilities.

---

## 5. Limitations & Responsible AI Note

- **Limitations**: Simulated OPD demand follows parameterized seasonality and Gaussian noise rather than real e-Aushadhi / HMIS logs; road transit uses static distances rather than live traffic feeds; Vercel serverless deployment uses a pure-Python mirror of the local OR-Tools/statsmodels solver to stay within Vercel's 250 MB function size limit.
- **Responsible AI & Governance**:
  - **Human-in-the-Loop Mandatory**: MediFlow AI generates *proposals*, never autonomous dispatch orders. Every transfer or PO requires explicit officer action (`Approve`, `Edit`, `Reject`) with reason codes logged in SQLite.
  - **Zero Hallucination Guarantee**: Copilot answers strictly cite outputs from live platform functions (`get_forecast`, `find_donors`, `simulate_transfer`, `explain_alert`) with an inspectable `Show calculation` trace.
  - **Equity Transparency**: VEN and remoteness multipliers are surfaced directly in the UI so district officials can audit prioritization decisions.

---

## 6. 2-Minute Hackathon Demo Script

1. **0:00–0:25 — Today's Risks & Counterfactual Hero**: Open the landing screen. Read the dynamic headline (*"X stockouts predicted in the next 10 days..."*) and highlight the 30-day **Counterfactual Impact Simulator** showing stockout-days avoided, patients protected, and ₹ waste saved.
2. **0:25–0:50 — Built-in Brief Demo Scenario**: Click **`Brief Demo`** in the Scenario Switcher. Show the exact brief matrix (`Med X: A=5, B=100, C=20`; `Med Y: A=80, B=10, C=15`; `Med Z: A=20, B=15, C=120`), verify Facility A runs out of X in **4.0 days**, and inspect how OR-Tools transfers B's near-expiry batch (`10d` left) to A while A sends Y and C sends Z.
3. **0:50–1:15 — Risk Radar & Stress Test**: Switch to **`Risk Radar Map`** to inspect color-coded facility risk nodes and animated transfer arcs. Drag the **What-If Stress Test** sliders (`Demand Surge +50%` or `Close DH-01↔CHC-02`) to watch the network re-route live.
4. **1:15–1:40 — Expiry FEFO, Procurement & Copilot**: Open **`Expiry & FEFO`** and **`Procurement & Equity`**, then click **`Ask MediFlow Copilot`** and ask *"Which PHCs will run out of ORS before Friday?"* Toggle **`Show calculation`** to verify grounded tool calls.
5. **1:40–2:00 — Trust Layer & PDF Export**: Open **`Trust Layer & Approvals`**, show quarantined corrupt records in the **Data-Quality Guard**, approve a transfer (logged to SQLite audit trail), and click **`Export Transfer Proposal (PDF)`** for the District Medical Officer.
