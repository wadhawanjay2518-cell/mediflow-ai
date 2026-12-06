import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import type { DashboardState, TransferProposal } from '../types';

export function exportTransferProposalPdf(
  state: DashboardState,
  selectedProposals?: TransferProposal[]
): void {
  const proposals =
    selectedProposals && selectedProposals.length > 0
      ? selectedProposals
      : state.transfer_proposals.filter((t) => t.status !== 'rejected');

  const doc = new jsPDF({ orientation: 'landscape', unit: 'pt', format: 'a4' });

  doc.setFillColor(15, 23, 42);
  doc.rect(0, 0, 842, 72, 'F');
  doc.setTextColor(255, 255, 255);
  doc.setFontSize(18);
  doc.text('MediFlow AI — Authorised Inter-Facility Transfer Proposal', 32, 34);
  doc.setFontSize(10);
  doc.setTextColor(148, 163, 184);
  doc.text(
    `Scenario: ${state.scenario}  |  Reference Date: ${state.reference_date}  |  Simulated District Network (Nashik Rural)  |  Status: PROPOSAL FOR AUTHORISED PERSONNEL`,
    32,
    54
  );

  doc.setTextColor(15, 23, 42);
  doc.setFontSize(11);
  doc.text(`Executive Summary: ${state.headline}`, 32, 96);
  doc.setFontSize(9.5);
  doc.setTextColor(71, 85, 105);
  doc.text(
    `30-Day Counterfactual Impact: ${state.counterfactual.stockout_days_avoided} stockout-days avoided  |  ` +
      `${state.counterfactual.patients_at_risk_avoided} patients protected  |  ` +
      `INR ${state.counterfactual.expiry_waste_saved_inr.toLocaleString('en-IN')} expiry waste saved  |  ` +
      `+${state.counterfactual.service_level_improvement_pct}% service level lift`,
    32,
    114
  );

  autoTable(doc, {
    startY: 130,
    head: [
      [
        'ID',
        'Medicine (VEN)',
        'From Donor',
        'To Recipient',
        'Batch (DTE)',
        'Qty',
        'Dist / ETA',
        'Cost (INR)',
        'Equity Score',
        'Status',
      ],
    ],
    body: proposals.map((t) => [
      t.id,
      `${t.medicine_name} [${t.ven}${t.cold_chain ? '/CC' : ''}]`,
      t.from_facility_name,
      t.to_facility_name,
      `${t.batch_id} (${t.batch_days_to_expiry}d)`,
      String(t.approved_quantity ?? t.quantity),
      `${t.distance_km} km / ${t.eta_hours}h`,
      `INR ${t.transport_cost_inr.toFixed(0)}`,
      `${t.equity_priority_score} (Conf ${(t.confidence_score * 100).toFixed(0)}%)`,
      t.status.toUpperCase(),
    ]),
    styles: { fontSize: 8.2, cellPadding: 5 },
    headStyles: { fillColor: [14, 116, 144], textColor: 255 },
    alternateRowStyles: { fillColor: [248, 250, 252] },
  });

  const finalY = (doc as unknown as { lastAutoTable?: { finalY: number } }).lastAutoTable?.finalY ?? 450;
  doc.setFontSize(9);
  doc.setTextColor(71, 85, 105);
  doc.text(
    'Authorised DMHO / Medical Officer Signature: ___________________________    Date: _______________    (Simulated Decision-Support Output Only)',
    32,
    Math.min(560, finalY + 36)
  );

  doc.save(`MediFlow-Transfer-Proposal-${state.scenario.replace(/\s+/g, '-')}.pdf`);
}
