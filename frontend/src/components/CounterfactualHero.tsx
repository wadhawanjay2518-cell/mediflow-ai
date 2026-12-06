import React from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ShieldCheck, HeartPulse, IndianRupee, TrendingUp } from 'lucide-react';
import type { CounterfactualSummary } from '../types';

interface Props {
  counterfactual: CounterfactualSummary;
  darkMode: boolean;
}

export const CounterfactualHero: React.FC<Props> = ({ counterfactual, darkMode }) => {
  const kpis = [
    {
      label: 'Stockout-Days Avoided (30d)',
      value: counterfactual.stockout_days_avoided.toLocaleString('en-IN'),
      sub: `${counterfactual.reactive_stockout_days} reactive → ${counterfactual.mediflow_stockout_days} MediFlow`,
      icon: ShieldCheck,
      accent: 'text-emerald-600 dark:text-emerald-400',
      bg: 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800/60',
    },
    {
      label: 'Patients-at-Risk Protected',
      value: counterfactual.patients_at_risk_avoided.toLocaleString('en-IN'),
      sub: `${counterfactual.reactive_patients_at_risk.toLocaleString('en-IN')} reactive → ${counterfactual.mediflow_patients_at_risk.toLocaleString('en-IN')} MediFlow`,
      icon: HeartPulse,
      accent: 'text-cyan-600 dark:text-cyan-400',
      bg: 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-200 dark:border-cyan-800/60',
    },
    {
      label: 'Expiry Waste Saved',
      value: `₹${counterfactual.expiry_waste_saved_inr.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`,
      sub: `₹${counterfactual.reactive_expiry_waste_inr.toLocaleString('en-IN', { maximumFractionDigits: 0 })} → ₹${counterfactual.mediflow_expiry_waste_inr.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`,
      icon: IndianRupee,
      accent: 'text-amber-600 dark:text-amber-400',
      bg: 'bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-800/60',
    },
    {
      label: 'Service Level Lift',
      value: `+${counterfactual.service_level_improvement_pct.toFixed(1)}%`,
      sub: `${counterfactual.reactive_service_level_pct.toFixed(1)}% → ${counterfactual.mediflow_service_level_pct.toFixed(1)}% fill rate`,
      icon: TrendingUp,
      accent: 'text-indigo-600 dark:text-indigo-400',
      bg: 'bg-indigo-50 dark:bg-indigo-950/40 border-indigo-200 dark:border-indigo-800/60',
    },
  ];

  const axisColor = darkMode ? '#94a3b8' : '#64748b';
  const gridColor = darkMode ? '#1e293b' : '#e2e8f0';

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 shadow-sm p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-cyan-600 dark:text-cyan-400">
            30-Day Counterfactual Impact Simulator
          </span>
          <h2 className="text-lg font-bold text-slate-900 dark:text-white">
            Reactive (Do Nothing) vs. MediFlow Proactive Plan
          </h2>
        </div>
        <span className="text-xs px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
          Simulated District Network · Seeded 30d Rollout
        </span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <div key={k.label} className={`rounded-xl border p-4 transition-all ${k.bg}`}>
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
                  {k.label}
                </span>
                <Icon className={`w-4 h-4 ${k.accent}`} />
              </div>
              <div className={`text-2xl font-extrabold mt-1.5 ${k.accent}`}>{k.value}</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">{k.sub}</div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 pt-1">
        <div className="rounded-xl border border-slate-200/80 dark:border-slate-800 p-3.5 bg-slate-50/50 dark:bg-slate-950/40">
          <div className="text-xs font-semibold text-slate-700 dark:text-slate-200 mb-2">
            Daily Active Stockouts (Facility × Medicine Pairs)
          </div>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={counterfactual.daily_series}>
                <defs>
                  <linearGradient id="reactiveGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#ef4444" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#ef4444" stopOpacity={0.02} />
                  </linearGradient>
                  <linearGradient id="mediflowGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="day" tick={{ fontSize: 11, fill: axisColor }} tickFormatter={(d: number) => `D${d}`} />
                <YAxis tick={{ fontSize: 11, fill: axisColor }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: darkMode ? '#0f172a' : '#ffffff',
                    borderColor: darkMode ? '#334155' : '#cbd5e1',
                    borderRadius: '0.5rem',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Area
                  type="monotone"
                  dataKey="reactive_stockouts"
                  name="Reactive (Do Nothing)"
                  stroke="#ef4444"
                  strokeWidth={2}
                  fill="url(#reactiveGrad)"
                />
                <Area
                  type="monotone"
                  dataKey="mediflow_stockouts"
                  name="MediFlow Plan"
                  stroke="#10b981"
                  strokeWidth={2}
                  fill="url(#mediflowGrad)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200/80 dark:border-slate-800 p-3.5 bg-slate-50/50 dark:bg-slate-950/40">
          <div className="text-xs font-semibold text-slate-700 dark:text-slate-200 mb-2">
            Daily Service Level (%) — Fill Rate Comparison
          </div>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={counterfactual.daily_series}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="day" tick={{ fontSize: 11, fill: axisColor }} tickFormatter={(d: number) => `D${d}`} />
                <YAxis domain={[50, 100]} tick={{ fontSize: 11, fill: axisColor }} unit="%" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: darkMode ? '#0f172a' : '#ffffff',
                    borderColor: darkMode ? '#334155' : '#cbd5e1',
                    borderRadius: '0.5rem',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Area
                  type="monotone"
                  dataKey="reactive_service_level"
                  name="Reactive Service %"
                  stroke="#f97316"
                  strokeWidth={2}
                  fillOpacity={0.12}
                  fill="#f97316"
                />
                <Area
                  type="monotone"
                  dataKey="mediflow_service_level"
                  name="MediFlow Service %"
                  stroke="#06b6d4"
                  strokeWidth={2.2}
                  fillOpacity={0.18}
                  fill="#06b6d4"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </section>
  );
};
