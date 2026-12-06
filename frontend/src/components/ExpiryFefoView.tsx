import React, { useMemo, useState } from 'react';
import { Clock, IndianRupee, PackageCheck } from 'lucide-react';
import type { ExpiryBatchRisk } from '../types';

interface Props {
  expiryRisks: ExpiryBatchRisk[];
}

export const ExpiryFefoView: React.FC<Props> = ({ expiryRisks }) => {
  const [filterAction, setFilterAction] = useState<string>('AT_RISK');

  const filtered = useMemo(() => {
    if (filterAction === 'ALL') return expiryRisks.slice(0, 60);
    if (filterAction === 'AT_RISK') {
      return expiryRisks.filter((e) => e.recommended_action !== 'Healthy').slice(0, 50);
    }
    return expiryRisks.filter((e) => e.recommended_action === filterAction);
  }, [expiryRisks, filterAction]);

  const totalWastedUnits = useMemo(
    () => expiryRisks.reduce((acc, e) => acc + e.projected_wasted_units, 0),
    [expiryRisks]
  );
  const totalWastedInr = useMemo(
    () => expiryRisks.reduce((acc, e) => acc + e.projected_wasted_value_inr, 0),
    [expiryRisks]
  );
  const transferCount = useMemo(
    () => expiryRisks.filter((e) => e.recommended_action === 'Transfer').length,
    [expiryRisks]
  );

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="rounded-xl border border-rose-200 dark:border-rose-900 bg-rose-50/70 dark:bg-rose-950/30 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-rose-700 dark:text-rose-300">
            <span>Projected Unmitigated Waste (INR)</span>
            <IndianRupee className="w-4 h-4" />
          </div>
          <div className="text-2xl font-extrabold text-rose-700 dark:text-rose-300 mt-1">
            ₹{totalWastedInr.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
          </div>
          <div className="text-[11px] text-rose-600/80 dark:text-rose-400 mt-0.5">
            {totalWastedUnits.toLocaleString('en-IN')} units expiring before local FEFO absorption
          </div>
        </div>
        <div className="rounded-xl border border-cyan-200 dark:border-cyan-900 bg-cyan-50/70 dark:bg-cyan-950/30 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-cyan-700 dark:text-cyan-300">
            <span>Transferable Near-Expiry Batches</span>
            <PackageCheck className="w-4 h-4" />
          </div>
          <div className="text-2xl font-extrabold text-cyan-700 dark:text-cyan-300 mt-1">
            {transferCount}
          </div>
          <div className="text-[11px] text-cyan-600/80 dark:text-cyan-400 mt-0.5">
            Eligible for lateral redistribution before shelf-life loss
          </div>
        </div>
        <div className="rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50/70 dark:bg-amber-950/30 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-amber-700 dark:text-amber-300">
            <span>Batches Under 30-Day Window</span>
            <Clock className="w-4 h-4" />
          </div>
          <div className="text-2xl font-extrabold text-amber-700 dark:text-amber-300 mt-1">
            {expiryRisks.filter((e) => e.days_to_expiry <= 30).length}
          </div>
          <div className="text-[11px] text-amber-600/80 dark:text-amber-400 mt-0.5">
            Tracked with daily FEFO counter drawdown simulation
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Batch-Level FEFO Expiry Intelligence
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              First-Expired, First-Out simulation comparing batch remaining shelf life against daily demand.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5 text-xs">
            {[
              { id: 'AT_RISK', label: 'At Risk Only' },
              { id: 'Transfer', label: 'Transfer' },
              { id: 'Prioritise Dispensing', label: 'Prioritise Dispensing' },
              { id: 'Return to Supplier', label: 'Return to Supplier' },
              { id: 'ALL', label: 'All Batches' },
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => setFilterAction(f.id)}
                className={`px-3 py-1.5 rounded-lg font-medium transition ${
                  filterAction === f.id
                    ? 'bg-cyan-600 text-white'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                <th className="py-2.5 pr-3">Batch</th>
                <th className="py-2.5 px-3">Facility</th>
                <th className="py-2.5 px-3">Medicine (VEN)</th>
                <th className="py-2.5 px-3">Stock / FEFO Used</th>
                <th className="py-2.5 px-3">Expiry (DTE)</th>
                <th className="py-2.5 px-3">Projected Waste</th>
                <th className="py-2.5 px-3">Risk Score</th>
                <th className="py-2.5 px-3">Action</th>
                <th className="py-2.5 pl-3">FEFO Rationale</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((b) => (
                <tr
                  key={b.batch_id}
                  className="border-b border-slate-100 dark:border-slate-800/70 hover:bg-slate-50/80 dark:hover:bg-slate-800/40"
                >
                  <td className="py-2.5 pr-3 font-mono font-semibold text-slate-800 dark:text-slate-200">
                    {b.batch_id}
                  </td>
                  <td className="py-2.5 px-3">{b.facility_name}</td>
                  <td className="py-2.5 px-3 font-medium">
                    {b.medicine_name}{' '}
                    <span className="text-[10px] px-1 py-0.5 rounded bg-slate-200 dark:bg-slate-800">
                      {b.ven}
                    </span>
                  </td>
                  <td className="py-2.5 px-3">
                    {b.quantity}u / <span className="text-emerald-600 dark:text-emerald-400">{b.fefo_consumed_before_expiry}u</span>
                  </td>
                  <td className="py-2.5 px-3">
                    {b.expiry_date} (<b>{b.days_to_expiry}d</b>)
                  </td>
                  <td className="py-2.5 px-3 font-semibold text-rose-600 dark:text-rose-400">
                    {b.projected_wasted_units}u (₹{b.projected_wasted_value_inr.toLocaleString('en-IN')})
                  </td>
                  <td className="py-2.5 px-3 font-bold">{b.expiry_risk_score}/100</td>
                  <td className="py-2.5 px-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold whitespace-nowrap ${
                        b.recommended_action === 'Transfer'
                          ? 'bg-cyan-100 text-cyan-800 dark:bg-cyan-950 dark:text-cyan-300'
                          : b.recommended_action === 'Return to Supplier'
                          ? 'bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300'
                          : b.recommended_action === 'Prioritise Dispensing'
                          ? 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
                          : 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                      }`}
                    >
                      {b.recommended_action}
                    </span>
                  </td>
                  <td className="py-2.5 pl-3 text-slate-600 dark:text-slate-400 max-w-xs">
                    {b.explanation}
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
