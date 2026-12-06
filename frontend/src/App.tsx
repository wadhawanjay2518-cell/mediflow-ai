import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  Bot,
  Clock,
  Map as MapIcon,
  Moon,
  ShieldCheck,
  ShoppingCart,
  Sun,
} from 'lucide-react';
import {
  fetchAuditLog,
  fetchDashboard,
  resolveAnomaly,
  runStressTest,
  submitApproval,
} from './api/client';
import type { AuditLogEntry, DashboardState, StressTestParams } from './types';
import { TodaysRisksView } from './components/TodaysRisksView';
import { RiskRadarMap } from './components/RiskRadarMap';
import { ExpiryFefoView } from './components/ExpiryFefoView';
import { ProcurementEquityView } from './components/ProcurementEquityView';
import { TrustLayerView } from './components/TrustLayerView';
import { StressTestPanel } from './components/StressTestPanel';
import { CopilotDrawer } from './components/CopilotDrawer';

type TabId = 'risks' | 'radar' | 'expiry' | 'procurement' | 'trust';

const PRESET_DEFAULTS: Record<string, Omit<StressTestParams, 'scenario'>> = {
  Normal: { demand_surge_pct: 0, supplier_delay_days: 0, closed_road: null, budget_cap_inr: 650000 },
  'Dengue outbreak': { demand_surge_pct: 85, supplier_delay_days: 2, closed_road: null, budget_cap_inr: 650000 },
  'Road closure': { demand_surge_pct: 10, supplier_delay_days: 1, closed_road: 'DH-01->CHC-02', budget_cap_inr: 650000 },
  'Supplier delay': { demand_surge_pct: 15, supplier_delay_days: 9, closed_road: null, budget_cap_inr: 650000 },
  'Brief Demo': { demand_surge_pct: 0, supplier_delay_days: 0, closed_road: null, budget_cap_inr: 650000 },
};

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabId>('risks');
  const [darkMode, setDarkMode] = useState<boolean>(false);
  const [copilotOpen, setCopilotOpen] = useState<boolean>(false);
  const [stressParams, setStressParams] = useState<StressTestParams>({
    scenario: 'Normal',
    ...PRESET_DEFAULTS.Normal,
  });
  const [state, setState] = useState<DashboardState | null>(null);
  const [auditLog, setAuditLog] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const debounceRef = useRef<number | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
  }, [darkMode]);

  const loadAll = useCallback(async (params: StressTestParams) => {
    setLoading(true);
    setError(null);
    try {
      const [dash, log] = await Promise.all([fetchDashboard(params), fetchAuditLog()]);
      setState(dash);
      setAuditLog(log);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load MediFlow AI backend');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll(stressParams);
  }, []);

  const handleSelectScenario = async (scenario: string) => {
    const preset = PRESET_DEFAULTS[scenario] ?? PRESET_DEFAULTS.Normal;
    const next: StressTestParams = { scenario, ...preset };
    setStressParams(next);
    await loadAll(next);
  };

  const handleStressChange = (next: StressTestParams) => {
    setStressParams(next);
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
    debounceRef.current = window.setTimeout(async () => {
      setLoading(true);
      try {
        const dash = await runStressTest(next);
        setState(dash);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Stress test optimization failed');
      } finally {
        setLoading(false);
      }
    }, 220);
  };

  const handleResetStress = () => {
    handleSelectScenario(stressParams.scenario);
  };

  const handleApproveAction = async (payload: {
    item_type: 'transfer' | 'procurement';
    item_id: string;
    action: 'approve' | 'edit' | 'reject';
    edited_quantity?: number;
    reason_code: string;
    reviewer: string;
  }) => {
    await submitApproval(stressParams.scenario, payload);
    await loadAll(stressParams);
  };

  const handleResolveAnomaly = async (id: string, status: 'resolved' | 'dismissed') => {
    await resolveAnomaly(id, status);
    await loadAll(stressParams);
  };

  const tabs: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }>; badge?: number }> = [
    {
      id: 'risks',
      label: "Today's Risks",
      icon: Activity,
      badge: state?.summary_counts.predicted_stockouts_10d,
    },
    { id: 'radar', label: 'Risk Radar Map', icon: MapIcon },
    {
      id: 'expiry',
      label: 'Expiry & FEFO',
      icon: Clock,
      badge: state?.summary_counts.expiry_at_risk_batches,
    },
    {
      id: 'procurement',
      label: 'Procurement & Equity',
      icon: ShoppingCart,
      badge: state?.summary_counts.procurement_orders,
    },
    {
      id: 'trust',
      label: 'Trust Layer & Approvals',
      icon: ShieldCheck,
      badge: state?.summary_counts.quarantined_anomalies,
    },
  ];

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 transition-colors">
      {/* Top Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-slate-900/90 backdrop-blur">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-emerald-500 flex items-center justify-center text-white font-black text-base shadow">
              M
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-extrabold text-base tracking-tight">MediFlow AI</span>
                <span className="hidden sm:inline-block text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-cyan-100 text-cyan-800 dark:bg-cyan-950 dark:text-cyan-300">
                  Simulated · Proposal Only
                </span>
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Proactive District Medicine Supply Intelligence · Nashik Rural (10 Facilities · 25 Meds)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={() => setDarkMode((d) => !d)}
              className="p-2 rounded-xl border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
              aria-label="Toggle dark mode"
              title="Toggle Dark Mode"
            >
              {darkMode ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-700" />}
            </button>
            <button
              onClick={() => setCopilotOpen(true)}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-900 dark:bg-cyan-600 hover:bg-slate-800 dark:hover:bg-cyan-500 text-white text-xs font-bold shadow transition"
            >
              <Bot className="w-4 h-4 text-cyan-300 dark:text-white" />
              <span>Ask MediFlow Copilot</span>
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex items-center gap-1 overflow-x-auto pb-2">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition ${
                  active
                    ? 'bg-cyan-600 text-white shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
                {tab.badge !== undefined && tab.badge > 0 && (
                  <span
                    className={`px-1.5 py-0.2 rounded-full text-[10px] font-bold ${
                      active
                        ? 'bg-white/20 text-white'
                        : 'bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200'
                    }`}
                  >
                    {tab.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-5">
        <StressTestPanel
          params={stressParams}
          loading={loading}
          onChange={handleStressChange}
          onReset={handleResetStress}
        />

        {error && (
          <div className="rounded-xl border border-rose-300 bg-rose-50 dark:bg-rose-950/40 p-4 text-xs text-rose-700 dark:text-rose-300">
            {error}
          </div>
        )}

        {!state && loading && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-12 text-center text-sm text-slate-500">
            Running Holt-Winters demand forecasts, FEFO simulation, and OR-Tools MILP optimizer...
          </div>
        )}

        {state && activeTab === 'risks' && (
          <TodaysRisksView
            state={state}
            darkMode={darkMode}
            onSelectScenario={handleSelectScenario}
            onNavigateTab={(t) => setActiveTab(t as TabId)}
          />
        )}

        {state && activeTab === 'radar' && (
          <RiskRadarMap
            facilities={state.facilities}
            roadEdges={state.road_edges}
            risks={state.stockout_risks}
            transfers={state.transfer_proposals}
          />
        )}

        {state && activeTab === 'expiry' && (
          <ExpiryFefoView expiryRisks={state.expiry_risks} />
        )}

        {state && activeTab === 'procurement' && (
          <ProcurementEquityView
            procurement={state.procurement_plan}
            facilities={state.facilities}
            budgetCapInr={stressParams.budget_cap_inr}
          />
        )}

        {state && activeTab === 'trust' && (
          <TrustLayerView
            state={state}
            auditLog={auditLog}
            onApproveAction={handleApproveAction}
            onResolveAnomaly={handleResolveAnomaly}
          />
        )}
      </main>

      <CopilotDrawer
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        stressParams={stressParams}
      />
    </div>
  );
};

export default App;
