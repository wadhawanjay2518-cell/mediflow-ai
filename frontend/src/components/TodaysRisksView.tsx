import React, { useMemo, useState } from 'react';
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertOctagon,
  ArrowRightLeft,
  ChevronRight,
  FileDown,
  Info,
  ShoppingCart,
  Snowflake,
} from 'lucide-react';
import type { DashboardState, StockoutRiskItem } from '../types';
import { CounterfactualHero } from './CounterfactualHero';
import { exportTransferProposalPdf } from '../utils/pdfExport';

interface Props {
  state: DashboardState;
  darkMode: boolean;
  onSelectScenario: (scenario: string) => void;
  onNavigateTab: (tab: string) => void;
}

const SCENARIOS = [
  'Normal',
  'Dengue outbreak',
  'Road closure',
  'Supplier delay',
  'Brief Demo',
];

export const TodaysRisksView: React.FC<Props> = ({
  state,
  darkMode,
  onSelectScenario,
  onNavigateTab,
}) => {
  const [selectedRiskKey, setSelectedRiskKey] = useState<string>('');

  const topRisks = useMemo(() => state.stockout_risks.slice(0, 14), [state.stockout_risks]);

  const activeRisk: StockoutRiskItem | undefined = useMemo(() => {
    if (selectedRiskKey) {
      const found = state.stockout_risks.find(
        (r) => `${r.facility_id}__${r.medicine_id}` === selectedRiskKey
      );
      if (found) return found;
    }
    return topRisks[0];
  }, [selectedRiskKey, state.stockout_risks, topRisks]);

  const axisColor = darkMode ? '#94a3b8' : '#64748b';
  const gridColor = darkMode ? '#1e293b' : '#e2e8f0';

  const briefMatrixRows = useMemo(() => {
    if (state.scenario !== 'Brief Demo') return [];
    const meds = ['MED-01', 'MED-02', 'MED-03'];
    const facs = ['CHC-01', 'CHC-02', 'CHC-03'];
    return meds.map((mid) => {
      const med = state.medicines.find((m) => m.id === mid);
      const counts: Record<string, StockoutRiskItem | undefined> = {};
      for (const fid of facs) {
        counts[fid] = state.stockout_risks.find(
          (r) => r.facility_id === fid && r.medicine_id === mid
        );
      }
      return { med, counts };
    });
  }, [state]);

  return (
    <div className="space-y-6">
      {/* Urgent Headline Banner */}
      <div className="rounded-2xl bg-gradient-to-r from-slate-900 via-cyan-950 to-slate-900 dark:from-slate-900 dark:via-cyan-950/90 dark:to-slate-900 text-white p-6 shadow-md border border-cyan-800/40">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-300">
              <AlertOctagon className="w-4 h-4 text-amber-400" />
              Today&apos;s Risks · {state.reference_date} · {state.scenario} Scenario
            </div>
            <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight">
              {state.headline}
            </h1>
            <p className="text-xs sm:text-sm text-slate-300 max-w-3xl">
              {state.scenario_description} Backtest accuracy across 250 series:{' '}
              <span className="font-semibold text-emerald-300">
                WAPE {state.summary_counts.avg_backtest_wape}% · MAPE {state.summary_counts.avg_backtest_mape}%
              </span>
              . All recommendations are proposals for authorised personnel.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              onClick={() => exportTransferProposalPdf(state)}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs shadow transition"
            >
              <FileDown className="w-4 h-4" />
              Export Transfer Proposal (PDF)
            </button>
            <button
              onClick={() => onNavigateTab('trust')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white font-semibold text-xs border border-white/15 transition"
            >
              Review Approval Queue ({state.summary_counts.transfer_proposals})
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Scenario Switcher Pills */}
        <div className="mt-4 pt-4 border-t border-white/10 flex flex-wrap items-center gap-2">
          <span className="text-[11px] uppercase tracking-wider text-slate-400 mr-1">
            Scenario Switcher:
          </span>
          {SCENARIOS.map((sc) => (
            <button
              key={sc}
              onClick={() => onSelectScenario(sc)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                state.scenario === sc
                  ? 'bg-amber-400 text-slate-950 shadow-sm'
                  : 'bg-white/10 text-slate-200 hover:bg-white/20'
              }`}
            >
              {sc}
            </button>
          ))}
        </div>
      </div>

      {/* Hero Impact Counterfactual Simulator */}
      <CounterfactualHero counterfactual={state.counterfactual} darkMode={darkMode} />

      {/* Brief Demo Exact Verification Card */}
      {state.scenario === 'Brief Demo' && (
        <div className="rounded-2xl border-2 border-amber-400/60 bg-amber-50/60 dark:bg-amber-950/20 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-xs font-bold uppercase tracking-wider text-amber-700 dark:text-amber-300">
                Built-In Hackathon Brief Demo Matrix
              </span>
              <h3 className="text-base font-bold text-slate-900 dark:text-white">
                Facility A / B / C Imbalance &amp; OR-Tools Lateral Solution
              </h3>
            </div>
            <span className="text-xs text-amber-800 dark:text-amber-200 font-medium">
              Facility A runs out of Med X in 4.0 days · Part of B&apos;s X stock expires in 10 days
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-amber-300/60 dark:border-amber-800/60 text-slate-600 dark:text-slate-300">
                  <th className="py-2 pr-4">Medicine</th>
                  <th className="py-2 px-3">Facility A (Sinnar CHC)</th>
                  <th className="py-2 px-3">Facility B (Igatpuri CHC)</th>
                  <th className="py-2 px-3">Facility C (Trimbak CHC)</th>
                  <th className="py-2 pl-3">OR-Tools Optimal Transfers</th>
                </tr>
              </thead>
              <tbody>
                {briefMatrixRows.map(({ med, counts }) => {
                  const medTransfers = state.transfer_proposals.filter(
                    (t) =>
                      t.medicine_id === med?.id &&
                      ['CHC-01', 'CHC-02', 'CHC-03'].includes(t.from_facility_id) &&
                      ['CHC-01', 'CHC-02', 'CHC-03'].includes(t.to_facility_id)
                  );
                  return (
                    <tr
                      key={med?.id}
                      className="border-b border-amber-200/50 dark:border-amber-900/40"
                    >
                      <td className="py-2.5 pr-4 font-bold text-slate-900 dark:text-white">
                        {med?.brief_alias} ({med?.name})
                      </td>
                      {['CHC-01', 'CHC-02', 'CHC-03'].map((fid) => {
                        const item = counts[fid];
                        const low = (item?.days_of_supply ?? 99) <= 6;
                        return (
                          <td key={fid} className="py-2.5 px-3">
                            <span
                              className={`font-bold ${
                                low
                                  ? 'text-red-600 dark:text-red-400'
                                  : 'text-emerald-700 dark:text-emerald-300'
                              }`}
                            >
                              {item?.current_usable_stock} units
                            </span>{' '}
                            <span className="text-slate-500 dark:text-slate-400">
                              ({item?.days_of_supply}d)
                            </span>
                          </td>
                        );
                      })}
                      <td className="py-2.5 pl-3 text-cyan-700 dark:text-cyan-300 font-semibold">
                        {medTransfers
                          .map(
                            (t) =>
                              `${t.from_facility_id.replace('CHC-0', 'Fac ').replace('Fac 1', 'A').replace('Fac 2', 'B').replace('Fac 3', 'C')} → ${t.to_facility_id.replace('CHC-01', 'A').replace('CHC-02', 'B').replace('CHC-03', 'C')}: ${t.quantity}u (Batch ${t.batch_days_to_expiry}d)`
                          )
                          .join(' | ')}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Split Grid: Top Stockout Risk Queue + Forecast Confidence Band & AI Decision Intelligence */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Left: Risk Queue */}
        <div className="xl:col-span-5 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              Prioritized Stockout Alerts (Top 14)
            </h3>
            <span className="text-[11px] text-slate-500 dark:text-slate-400">
              Click row to inspect forecast &amp; rationale
            </span>
          </div>
          <div className="space-y-2 max-h-[540px] overflow-y-auto pr-1">
            {topRisks.map((r) => {
              const key = `${r.facility_id}__${r.medicine_id}`;
              const isSelected =
                activeRisk &&
                `${activeRisk.facility_id}__${activeRisk.medicine_id}` === key;
              const hasTransfer = state.transfer_proposals.some(
                (t) =>
                  t.to_facility_id === r.facility_id &&
                  t.medicine_id === r.medicine_id &&
                  t.status !== 'rejected'
              );
              return (
                <button
                  key={key}
                  onClick={() => setSelectedRiskKey(key)}
                  className={`w-full text-left rounded-xl border p-3 transition ${
                    isSelected
                      ? 'border-cyan-500 bg-cyan-50/70 dark:bg-cyan-950/30'
                      : 'border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/60'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span
                        className={`text-[10px] font-extrabold px-1.5 py-0.5 rounded ${
                          r.ven === 'V'
                            ? 'bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300'
                            : r.ven === 'E'
                            ? 'bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300'
                            : 'bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
                        }`}
                      >
                        {r.ven}
                      </span>
                      <span className="text-xs font-bold text-slate-900 dark:text-white truncate">
                        {r.medicine_name}
                      </span>
                      {r.cold_chain && <Snowflake className="w-3 h-3 text-cyan-500 shrink-0" />}
                    </div>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 ${
                        r.risk_level === 'CRITICAL'
                          ? 'bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300'
                          : r.risk_level === 'HIGH'
                          ? 'bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300'
                          : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
                      }`}
                    >
                      {r.days_of_supply}d · {Math.round(r.prob_stockout_14d * 100)}% 14d
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                    <span>
                      {r.facility_name} ({r.current_usable_stock}u stock · {r.avg_daily_demand}/d)
                    </span>
                    <span className="inline-flex items-center gap-1 font-semibold">
                      {hasTransfer ? (
                        <span className="text-cyan-600 dark:text-cyan-400 inline-flex items-center gap-0.5">
                          <ArrowRightLeft className="w-3 h-3" /> Transfer Ready
                        </span>
                      ) : (
                        <span className="text-amber-600 dark:text-amber-400 inline-flex items-center gap-0.5">
                          <ShoppingCart className="w-3 h-3" /> Needs Order
                        </span>
                      )}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right: Forecast Confidence Chart + 5-Part Decision Intelligence */}
        {activeRisk && (
          <div className="xl:col-span-7 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-cyan-600 dark:text-cyan-400">
                  Probabilistic Demand Forecast &amp; AI Decision Intelligence
                </div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  {activeRisk.facility_name} — {activeRisk.medicine_name}
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Model: {activeRisk.model_used} · Stockout Prob: <b>{Math.round(activeRisk.prob_stockout_7d * 100)}% (7d)</b> / <b>{Math.round(activeRisk.prob_stockout_14d * 100)}% (14d)</b> · Expected Stockout: <b>{activeRisk.expected_stockout_date ?? '>45d'}</b>
                </p>
              </div>
              <div className="flex gap-2 text-[11px]">
                <span className="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 font-semibold text-slate-700 dark:text-slate-200">
                  Backtest WAPE: {activeRisk.backtest_wape}%
                </span>
                <span className="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 font-semibold text-slate-700 dark:text-slate-200">
                  MAPE: {activeRisk.backtest_mape}%
                </span>
              </div>
            </div>

            {/* Confidence Band Chart */}
            <div className="h-56 rounded-xl border border-slate-200/80 dark:border-slate-800 p-3 bg-slate-50/50 dark:bg-slate-950/40">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={activeRisk.forecast_series.map((pt) => ({
                    ...pt,
                    range95: [pt.lower_95, pt.upper_95],
                    range80: [pt.lower_80, pt.upper_80],
                  }))}
                  margin={{ top: 20, right: 16, left: 0, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                  <XAxis
                    dataKey="day_offset"
                    tick={{ fontSize: 11, fill: axisColor }}
                    tickFormatter={(d: number) => `D+${d}`}
                  />
                  <YAxis tick={{ fontSize: 11, fill: axisColor }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: darkMode ? '#0f172a' : '#ffffff',
                      borderColor: darkMode ? '#334155' : '#cbd5e1',
                      borderRadius: '0.5rem',
                      fontSize: '12px',
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="range95"
                    name="95% Confidence Band"
                    stroke="none"
                    fill="#06b6d4"
                    fillOpacity={0.16}
                  />
                  <Area
                    type="monotone"
                    dataKey="range80"
                    name="80% Confidence Band"
                    stroke="none"
                    fill="#06b6d4"
                    fillOpacity={0.28}
                  />
                  <Line
                    type="monotone"
                    dataKey="predicted"
                    name="Mean Forecast (units/day)"
                    stroke="#0891b2"
                    strokeWidth={2.5}
                    dot={false}
                  />
                  {activeRisk.days_of_supply <= 30 && (
                    <ReferenceLine
                      x={Math.max(1, Math.round(activeRisk.days_of_supply))}
                      stroke="#ef4444"
                      strokeDasharray="4 4"
                      label={{
                        value: `Stockout (~${activeRisk.days_of_supply}d)`,
                        fill: '#ef4444',
                        fontSize: 11,
                        fontWeight: 700,
                        position: 'top',
                      }}
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            {/* Grounded 5-Part Decision Explanation */}
            {activeRisk.explanation && (
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-4 space-y-2.5 text-xs">
                <div className="flex items-center gap-1.5 font-bold text-slate-900 dark:text-white">
                  <Info className="w-4 h-4 text-cyan-500" />
                  Grounded Decision Explanation
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div>
                    <div className="font-semibold text-slate-600 dark:text-slate-400">
                      1. Why Shortage Occurs
                    </div>
                    <p className="text-slate-800 dark:text-slate-200 mt-0.5">
                      {activeRisk.explanation.why_shortage_occurs}
                    </p>
                  </div>
                  <div>
                    <div className="font-semibold text-slate-600 dark:text-slate-400">
                      2. Recommended Action
                    </div>
                    <p className="text-emerald-700 dark:text-emerald-300 font-medium mt-0.5">
                      {activeRisk.explanation.recommended_action}
                    </p>
                  </div>
                  <div>
                    <div className="font-semibold text-slate-600 dark:text-slate-400">
                      3. Rejected Alternatives &amp; Why
                    </div>
                    <ul className="list-disc pl-4 text-slate-700 dark:text-slate-300 mt-0.5 space-y-0.5">
                      {activeRisk.explanation.rejected_alternatives.length > 0 ? (
                        activeRisk.explanation.rejected_alternatives.map((alt, i) => (
                          <li key={i}>{alt}</li>
                        ))
                      ) : (
                        <li>No alternative donors needed.</li>
                      )}
                    </ul>
                  </div>
                  <div>
                    <div className="font-semibold text-slate-600 dark:text-slate-400">
                      4. Risk If No Action Taken
                    </div>
                    <p className="text-rose-700 dark:text-rose-300 font-medium mt-0.5">
                      {activeRisk.explanation.risk_if_no_action}
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
