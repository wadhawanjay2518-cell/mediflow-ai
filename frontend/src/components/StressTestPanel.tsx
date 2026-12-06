import React from 'react';
import { SlidersHorizontal, RotateCcw } from 'lucide-react';
import type { StressTestParams } from '../types';

interface Props {
  params: StressTestParams;
  loading: boolean;
  onChange: (next: StressTestParams) => void;
  onReset: () => void;
}

const ROAD_OPTIONS = [
  { value: '', label: 'All Roads Open' },
  { value: 'DH-01->CHC-02', label: 'Close DH-01 ↔ CHC-02 (Igatpuri Hwy)' },
  { value: 'DH-01->CHC-01', label: 'Close DH-01 ↔ CHC-01 (Sinnar Hwy)' },
  { value: 'DH-01->CHC-03', label: 'Close DH-01 ↔ CHC-03 (Trimbak Rd)' },
  { value: 'CHC-03->PHC-03', label: 'Close CHC-03 ↔ PHC-03 (Peint Ghat)' },
];

export const StressTestPanel: React.FC<Props> = ({
  params,
  loading,
  onChange,
  onReset,
}) => {
  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="w-4 h-4 text-cyan-500" />
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800 dark:text-slate-100">
            What-If Stress Test (Live OR-Tools Re-Optimization)
          </h3>
          {loading && (
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-cyan-100 dark:bg-cyan-950 text-cyan-700 dark:text-cyan-300 animate-pulse">
              Re-optimizing MILP...
            </span>
          )}
        </div>
        <button
          onClick={onReset}
          className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-md border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <RotateCcw className="w-3 h-3" /> Reset Preset
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
        <div>
          <div className="flex justify-between font-medium mb-1">
            <span>Demand Surge</span>
            <span className="text-cyan-600 dark:text-cyan-400 font-bold">
              +{params.demand_surge_pct}%
            </span>
          </div>
          <input
            type="range"
            min={0}
            max={150}
            step={5}
            value={params.demand_surge_pct}
            onChange={(e) =>
              onChange({ ...params, demand_surge_pct: Number(e.target.value) })
            }
            className="w-full accent-cyan-600"
          />
        </div>

        <div>
          <div className="flex justify-between font-medium mb-1">
            <span>Supplier Delay</span>
            <span className="text-amber-600 dark:text-amber-400 font-bold">
              +{params.supplier_delay_days} days
            </span>
          </div>
          <input
            type="range"
            min={0}
            max={14}
            step={1}
            value={params.supplier_delay_days}
            onChange={(e) =>
              onChange({ ...params, supplier_delay_days: Number(e.target.value) })
            }
            className="w-full accent-amber-500"
          />
        </div>

        <div>
          <div className="flex justify-between font-medium mb-1">
            <span>District Budget Cap</span>
            <span className="text-emerald-600 dark:text-emerald-400 font-bold">
              ₹{(params.budget_cap_inr / 100000).toFixed(1)}L
            </span>
          </div>
          <input
            type="range"
            min={200000}
            max={1000000}
            step={50000}
            value={params.budget_cap_inr}
            onChange={(e) =>
              onChange({ ...params, budget_cap_inr: Number(e.target.value) })
            }
            className="w-full accent-emerald-600"
          />
        </div>

        <div>
          <label className="block font-medium mb-1">Closed Road Corridor</label>
          <select
            value={params.closed_road ?? ''}
            onChange={(e) =>
              onChange({
                ...params,
                closed_road: e.target.value === '' ? null : e.target.value,
              })
            }
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 text-xs"
          >
            {ROAD_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
      </div>
    </div>
  );
};
