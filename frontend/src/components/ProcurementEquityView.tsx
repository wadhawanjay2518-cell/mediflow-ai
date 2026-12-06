import React from 'react';
import { Scale, ShoppingBag, AlertCircle } from 'lucide-react';
import type { Facility, ProcurementItem } from '../types';

interface Props {
  procurement: ProcurementItem[];
  facilities: Facility[];
  budgetCapInr: number;
}

export const ProcurementEquityView: React.FC<Props> = ({
  procurement,
  facilities,
  budgetCapInr,
}) => {
  const totalSpend = procurement.reduce((acc, p) => acc + p.estimated_cost_inr, 0);
  const bridgeCount = procurement.filter((p) => p.transfer_bridge_needed).length;

  return (
    <div className="space-y-5">
      {/* Transparent Equity & Priority Weighting Card */}
      <div className="rounded-2xl border border-indigo-200 dark:border-indigo-900/70 bg-indigo-50/60 dark:bg-indigo-950/25 p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Scale className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Transparent Equity &amp; Priority Score Formula
            </h3>
          </div>
          <span className="text-xs font-semibold px-3 py-1 rounded-full bg-indigo-100 dark:bg-indigo-900/60 text-indigo-800 dark:text-indigo-200">
            Priority = VEN Weight × Facility Equity Weight × Stockout Risk
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="rounded-xl bg-white/80 dark:bg-slate-900/80 border border-indigo-100 dark:border-indigo-900 p-3.5">
            <div className="font-bold text-slate-800 dark:text-slate-100 mb-1.5">
              Clinical Criticality (VEN Weights &amp; Target Service Levels)
            </div>
            <ul className="space-y-1 text-slate-600 dark:text-slate-300">
              <li><b>Vital (V):</b> Weight <b>10.0×</b> · 99% Service Level (z = 2.33) — Insulin, Oxytocin, ORS, Anti-Snake Venom, IV Fluids</li>
              <li><b>Essential (E):</b> Weight <b>4.0×</b> · 95% Service Level (z = 1.65) — Antibiotics, Cardiovascular, Pediatric Zinc</li>
              <li><b>Non-Essential (N):</b> Weight <b>1.0×</b> · 90% Service Level (z = 1.28) — Symptomatic relief &amp; supplements</li>
            </ul>
          </div>
          <div className="rounded-xl bg-white/80 dark:bg-slate-900/80 border border-indigo-100 dark:border-indigo-900 p-3.5">
            <div className="font-bold text-slate-800 dark:text-slate-100 mb-1.5">
              Remote &amp; Tribal Facility Equity Multipliers
            </div>
            <div className="flex flex-wrap gap-1.5">
              {facilities.map((f) => (
                <span
                  key={f.id}
                  className="px-2 py-1 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200"
                >
                  <b>{f.id}</b>: {f.equity_weight.toFixed(2)}×
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Summary & Budget Cap Bar */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <ShoppingBag className="w-4 h-4 text-cyan-500" />
              Proactive Procurement Plan (Reorder Point + Safety Stock)
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Safety stock uses lead-time variability: SS = z · √(L·σ_d² + d̄²·σ_L²).{' '}
              <b>{bridgeCount}</b> lines flagged where lateral transfers must bridge supplier lead-time gaps.
            </p>
          </div>
          <div className="text-right text-xs">
            <div className="font-bold text-slate-900 dark:text-white">
              Allocated: ₹{totalSpend.toLocaleString('en-IN', { maximumFractionDigits: 0 })} / ₹
              {budgetCapInr.toLocaleString('en-IN', { maximumFractionDigits: 0 })} Cap
            </div>
            <div className="w-52 h-2 bg-slate-200 dark:bg-slate-800 rounded-full overflow-hidden mt-1 ml-auto">
              <div
                className="h-full bg-cyan-500 rounded-full"
                style={{ width: `${Math.min(100, (totalSpend / Math.max(1, budgetCapInr)) * 100)}%` }}
              />
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                <th className="py-2.5 pr-3">PO ID</th>
                <th className="py-2.5 px-3">Facility</th>
                <th className="py-2.5 px-3">Medicine (VEN)</th>
                <th className="py-2.5 px-3">Stock / ROP (SS)</th>
                <th className="py-2.5 px-3">Lead Time</th>
                <th className="py-2.5 px-3">Order Qty (Allocated)</th>
                <th className="py-2.5 px-3">Order By</th>
                <th className="py-2.5 px-3">Bridge Flag</th>
                <th className="py-2.5 pl-3">Priority Score</th>
              </tr>
            </thead>
            <tbody>
              {procurement.map((po) => (
                <tr
                  key={po.id}
                  className="border-b border-slate-100 dark:border-slate-800/70 hover:bg-slate-50/70 dark:hover:bg-slate-800/40"
                >
                  <td className="py-2.5 pr-3 font-mono font-semibold">{po.id}</td>
                  <td className="py-2.5 px-3">{po.facility_name}</td>
                  <td className="py-2.5 px-3 font-medium">
                    {po.medicine_name}{' '}
                    <span className="text-[10px] px-1 py-0.5 rounded bg-slate-200 dark:bg-slate-800">
                      {po.ven} · {po.service_level_pct}%
                    </span>
                  </td>
                  <td className="py-2.5 px-3">
                    {po.current_usable_stock}u / <b>{po.reorder_point}u</b> (SS {po.safety_stock}u)
                  </td>
                  <td className="py-2.5 px-3">{po.lead_time_days}d</td>
                  <td className="py-2.5 px-3 font-semibold">
                    {po.budget_allocated_qty}u{' '}
                    <span className="text-slate-400 font-normal">
                      (rec {po.recommended_order_qty}u · ₹{po.estimated_cost_inr.toLocaleString('en-IN')})
                    </span>
                  </td>
                  <td className="py-2.5 px-3 font-medium">{po.order_by_date}</td>
                  <td className="py-2.5 px-3">
                    {po.transfer_bridge_needed ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300 font-bold text-[10px]">
                        <AlertCircle className="w-3 h-3" />
                        Bridge {po.bridge_gap_days}d
                      </span>
                    ) : (
                      <span className="text-emerald-600 dark:text-emerald-400 font-medium">
                        Covered
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pl-3 font-bold text-indigo-600 dark:text-indigo-400">
                    {po.priority_score}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
