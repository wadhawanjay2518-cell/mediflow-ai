import React, { useState } from 'react';
import {
  CheckCircle2,
  Edit3,
  FileDown,
  ShieldAlert,
  ShieldCheck,
  XCircle,
  ClipboardList,
} from 'lucide-react';
import type {
  AuditLogEntry,
  DashboardState,
  DataQualityAnomaly,
  TransferProposal,
} from '../types';
import { exportTransferProposalPdf } from '../utils/pdfExport';

interface Props {
  state: DashboardState;
  auditLog: AuditLogEntry[];
  onApproveAction: (payload: {
    item_type: 'transfer' | 'procurement';
    item_id: string;
    action: 'approve' | 'edit' | 'reject';
    edited_quantity?: number;
    reason_code: string;
    reviewer: string;
  }) => Promise<void>;
  onResolveAnomaly: (id: string, status: 'resolved' | 'dismissed') => Promise<void>;
}

const REASON_CODES = [
  'CLINICAL_REVIEW_OK',
  'COLD_CHAIN_VERIFIED',
  'LOCAL_SURPLUS_CONFIRMED',
  'ROAD_DISPATCH_ADJUSTED',
  'BUDGET_REALLOCATED',
  'REJECTED_OPERATIONAL_CONFLICT',
];

export const TrustLayerView: React.FC<Props> = ({
  state,
  auditLog,
  onApproveAction,
  onResolveAnomaly,
}) => {
  const [reviewer, setReviewer] = useState('Dr. A. Deshmukh (DMHO)');
  const [reasonCode, setReasonCode] = useState(REASON_CODES[0]);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editQty, setEditQty] = useState<number>(0);

  const startEdit = (t: TransferProposal) => {
    setEditingId(t.id);
    setEditQty(t.approved_quantity ?? t.quantity);
  };

  return (
    <div className="space-y-6">
      {/* Data-Quality Guard Quarantine */}
      <div className="rounded-2xl border border-amber-300/70 dark:border-amber-900 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-amber-500" />
              Data-Quality Guard (Pre-Model Quarantine)
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Corrupt stock/consumption records are quarantined before reaching forecasting or OR-Tools optimization.
            </p>
          </div>
          <span className="text-xs font-bold px-3 py-1 rounded-full bg-amber-100 dark:bg-amber-950 text-amber-800 dark:text-amber-200">
            {state.anomalies.filter((a) => a.status === 'quarantined').length} Active Quarantined
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 px-3">Rule Triggered</th>
                <th className="py-2 px-3">Facility / Med</th>
                <th className="py-2 px-3">Observed Anomaly</th>
                <th className="py-2 px-3">Expected Range</th>
                <th className="py-2 px-3">Status</th>
                <th className="py-2 pl-3">Action</th>
              </tr>
            </thead>
            <tbody>
              {state.anomalies.map((a: DataQualityAnomaly) => (
                <tr key={a.id} className="border-b border-slate-100 dark:border-slate-800/70">
                  <td className="py-2 pr-3 font-mono font-semibold">{a.id}</td>
                  <td className="py-2 px-3 font-bold text-rose-600 dark:text-rose-400">
                    {a.rule_triggered}
                  </td>
                  <td className="py-2 px-3">
                    {a.facility_id} · {a.medicine_id}
                  </td>
                  <td className="py-2 px-3">{a.observed_value}</td>
                  <td className="py-2 px-3 text-slate-500">{a.expected_range}</td>
                  <td className="py-2 px-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        a.status === 'quarantined'
                          ? 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
                          : 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                      }`}
                    >
                      {a.status}
                    </span>
                  </td>
                  <td className="py-2 pl-3">
                    {a.status === 'quarantined' && (
                      <div className="flex gap-1.5">
                        <button
                          onClick={() => onResolveAnomaly(a.id, 'resolved')}
                          className="px-2 py-1 rounded bg-emerald-600 text-white text-[11px] hover:bg-emerald-500"
                        >
                          Verify Fixed
                        </button>
                        <button
                          onClick={() => onResolveAnomaly(a.id, 'dismissed')}
                          className="px-2 py-1 rounded bg-slate-200 dark:bg-slate-800 text-[11px]"
                        >
                          Dismiss
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Human-in-the-Loop Transfer Approval Queue */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-emerald-500" />
              Human-in-the-Loop Transfer Approval Queue
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              No physical movement occurs automatically. Every transfer proposal requires authorised review.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <input
              type="text"
              value={reviewer}
              onChange={(e) => setReviewer(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5 w-48"
              aria-label="Authorised Reviewer"
            />
            <select
              value={reasonCode}
              onChange={(e) => setReasonCode(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1.5"
            >
              {REASON_CODES.map((rc) => (
                <option key={rc} value={rc}>
                  {rc}
                </option>
              ))}
            </select>
            <button
              onClick={() => exportTransferProposalPdf(state)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white font-semibold"
            >
              <FileDown className="w-3.5 h-3.5" /> Export PDF
            </button>
          </div>
        </div>

        <div className="space-y-3">
          {state.transfer_proposals.slice(0, 20).map((t) => (
            <div
              key={t.id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 bg-slate-50/60 dark:bg-slate-950/40 flex flex-col lg:flex-row lg:items-center justify-between gap-3"
            >
              <div className="space-y-1 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono font-bold text-slate-900 dark:text-white">{t.id}</span>
                  <span className="font-bold text-cyan-700 dark:text-cyan-300">
                    {t.from_facility_name} → {t.to_facility_name}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800 font-semibold">
                    {t.medicine_name} ({t.ven})
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                      t.status === 'approved'
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                        : t.status === 'edited'
                        ? 'bg-indigo-100 text-indigo-800 dark:bg-indigo-950 dark:text-indigo-300'
                        : t.status === 'rejected'
                        ? 'bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300'
                        : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
                    }`}
                  >
                    {t.status}
                  </span>
                </div>
                <div className="text-slate-600 dark:text-slate-300">
                  Qty: <b>{t.approved_quantity ?? t.quantity}u</b> · Batch {t.batch_id} ({t.batch_days_to_expiry}d left) · {t.distance_km} km / ETA {t.eta_hours}h · Cost ₹{t.transport_cost_inr} · Equity Score <b>{t.equity_priority_score}</b> · Confidence <b>{Math.round(t.confidence_score * 100)}%</b>
                </div>
                {t.explanation?.rejected_alternatives?.length > 0 && (
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">
                    Rejected alternative: {t.explanation.rejected_alternatives[0]}
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0 text-xs">
                {editingId === t.id ? (
                  <>
                    <input
                      type="number"
                      min={1}
                      max={t.quantity * 2}
                      value={editQty}
                      onChange={(e) => setEditQty(Number(e.target.value))}
                      className="w-20 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1"
                    />
                    <button
                      onClick={async () => {
                        await onApproveAction({
                          item_type: 'transfer',
                          item_id: t.id,
                          action: 'edit',
                          edited_quantity: editQty,
                          reason_code: reasonCode,
                          reviewer,
                        });
                        setEditingId(null);
                      }}
                      className="px-2.5 py-1.5 rounded-lg bg-indigo-600 text-white font-semibold"
                    >
                      Save
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      onClick={() =>
                        onApproveAction({
                          item_type: 'transfer',
                          item_id: t.id,
                          action: 'approve',
                          reason_code: reasonCode,
                          reviewer,
                        })
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> Approve
                    </button>
                    <button
                      onClick={() => startEdit(t)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-200 dark:bg-slate-800 hover:bg-slate-300 dark:hover:bg-slate-700 font-semibold"
                    >
                      <Edit3 className="w-3.5 h-3.5" /> Edit
                    </button>
                    <button
                      onClick={() =>
                        onApproveAction({
                          item_type: 'transfer',
                          item_id: t.id,
                          action: 'reject',
                          reason_code: reasonCode,
                          reviewer,
                        })
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-semibold"
                    >
                      <XCircle className="w-3.5 h-3.5" /> Reject
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Persistent SQLite Audit Trail */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
        <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <ClipboardList className="w-5 h-5 text-cyan-500" />
          Immutable SQLite Audit Trail ({auditLog.length} entries)
        </h3>
        {auditLog.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            No approvals logged yet in this session. Approve, edit, or reject a transfer above to record an audit entry.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 px-3">Scenario</th>
                  <th className="py-2 px-3">Item</th>
                  <th className="py-2 px-3">Action</th>
                  <th className="py-2 px-3">Qty Change</th>
                  <th className="py-2 px-3">Reason Code</th>
                  <th className="py-2 pl-3">Authorised Officer</th>
                </tr>
              </thead>
              <tbody>
                {auditLog.map((entry) => (
                  <tr key={entry.id} className="border-b border-slate-100 dark:border-slate-800/60">
                    <td className="py-2 pr-3 font-mono">{entry.timestamp}</td>
                    <td className="py-2 px-3">{entry.scenario}</td>
                    <td className="py-2 px-3 font-semibold">{entry.item_id}</td>
                    <td className="py-2 px-3 uppercase font-bold">{entry.action}</td>
                    <td className="py-2 px-3">
                      {entry.previous_qty} → {entry.new_qty}
                    </td>
                    <td className="py-2 px-3 font-mono">{entry.reason_code}</td>
                    <td className="py-2 pl-3">{entry.reviewer}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
