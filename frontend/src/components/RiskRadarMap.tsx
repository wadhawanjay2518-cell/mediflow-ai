import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import { Snowflake, AlertTriangle, ArrowRight, MapPin } from 'lucide-react';
import type { Facility, RoadEdge, StockoutRiskItem, TransferProposal } from '../types';

interface Props {
  facilities: Facility[];
  roadEdges: RoadEdge[];
  risks: StockoutRiskItem[];
  transfers: TransferProposal[];
}

export const RiskRadarMap: React.FC<Props> = ({
  facilities,
  roadEdges,
  risks,
  transfers,
}) => {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const [selectedFacId, setSelectedFacId] = useState<string>(facilities[1]?.id || 'CHC-01');
  const [selectedMedId, setSelectedMedId] = useState<string>('ALL');

  const uniqueMedicines = useMemo(() => {
    const map = new Map<string, string>();
    for (const r of risks) map.set(r.medicine_id, r.medicine_name);
    return Array.from(map.entries());
  }, [risks]);

  const facWorstRisk = useMemo(() => {
    const m: Record<string, { score: number; criticalCount: number; totalCount: number }> = {};
    for (const r of risks) {
      if (selectedMedId !== 'ALL' && r.medicine_id !== selectedMedId) continue;
      const curr = m[r.facility_id] ?? { score: 0, criticalCount: 0, totalCount: 0 };
      const isHigh = r.risk_level === 'CRITICAL' || r.risk_level === 'HIGH';
      curr.totalCount += 1;
      if (isHigh) curr.criticalCount += 1;
      if (selectedMedId !== 'ALL') {
        curr.score = Math.max(curr.score, r.prob_stockout_14d);
      } else {
        // Overall facility exposure index scaled to [0, 1]
        curr.score = Math.min(1, curr.criticalCount / 5.5);
      }
      m[r.facility_id] = curr;
    }
    return m;
  }, [risks, selectedMedId]);

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current, {
      center: [20.12, 73.76],
      zoom: 9,
      zoomControl: true,
    });
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap',
      maxZoom: 16,
    }).addTo(map);
    const lg = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = lg;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const lg = layerGroupRef.current;
    if (!lg) return;
    lg.clearLayers();

    const facMap = new Map(facilities.map((f) => [f.id, f]));

    // Draw road network edges (deduplicated undirected)
    const seenPairs = new Set<string>();
    for (const e of roadEdges) {
      const pairKey = [e.from_id, e.to_id].sort().join('--');
      if (seenPairs.has(pairKey)) continue;
      seenPairs.add(pairKey);
      const src = facMap.get(e.from_id);
      const dst = facMap.get(e.to_id);
      if (!src || !dst) continue;

      L.polyline(
        [
          [src.lat, src.lng],
          [dst.lat, dst.lng],
        ],
        {
          color: e.is_closed ? '#ef4444' : '#94a3b8',
          weight: e.is_closed ? 3.5 : 1.5,
          opacity: e.is_closed ? 0.9 : 0.45,
          dashArray: e.is_closed ? '6, 6' : undefined,
        }
      )
        .bindTooltip(
          e.is_closed
            ? `ROAD CLOSED: ${src.id} ↔ ${dst.id}`
            : `${src.id} ↔ ${dst.id} (${e.distance_km} km, ${e.transit_hours}h)`,
          { sticky: true }
        )
        .addTo(lg);
    }

    // Draw animated transfer arrows for active OR-Tools proposals
    const seenTransferRoutes = new Map<string, TransferProposal[]>();
    for (const t of transfers) {
      if (t.status === 'rejected') continue;
      if (selectedMedId !== 'ALL' && t.medicine_id !== selectedMedId) continue;
      const k = `${t.from_facility_id}->${t.to_facility_id}`;
      const list = seenTransferRoutes.get(k) ?? [];
      list.push(t);
      seenTransferRoutes.set(k, list);
    }

    for (const [, routeTransfers] of seenTransferRoutes.entries()) {
      const first = routeTransfers[0];
      const src = facMap.get(first.from_facility_id);
      const dst = facMap.get(first.to_facility_id);
      if (!src || !dst) continue;

      // Slight curve midpoint
      const midLat = (src.lat + dst.lat) / 2 + 0.025;
      const midLng = (src.lng + dst.lng) / 2 + 0.018;

      const line = L.polyline(
        [
          [src.lat, src.lng],
          [midLat, midLng],
          [dst.lat, dst.lng],
        ],
        {
          color: '#06b6d4',
          weight: 3.5,
          opacity: 0.92,
          className: 'animated-transfer-line',
        }
      );

      const summary = routeTransfers
        .slice(0, 3)
        .map((t) => `${t.medicine_name}: ${t.approved_quantity ?? t.quantity}u`)
        .join('<br/>');
      line.bindTooltip(
        `<div style="font-size:11px"><strong>${src.id} → ${dst.id}</strong> (${first.eta_hours}h)<br/>${summary}</div>`,
        { sticky: true }
      );
      line.addTo(lg);

      // Arrowhead marker near destination
      const arrowLat = midLat * 0.25 + dst.lat * 0.75;
      const arrowLng = midLng * 0.25 + dst.lng * 0.75;
      L.circleMarker([arrowLat, arrowLng], {
        radius: 4.5,
        color: '#0891b2',
        fillColor: '#22d3ee',
        fillOpacity: 1,
        weight: 1.5,
      }).addTo(lg);
    }

    // Draw facility nodes colored by stockout probability
    for (const f of facilities) {
      const info = facWorstRisk[f.id] ?? { score: 0, criticalCount: 0, totalCount: 0 };
      const probPct = Math.round(info.score * 100);
      const fill =
        info.score >= 0.65 ? '#ef4444' : info.score >= 0.35 ? '#f59e0b' : '#10b981';
      const radius = f.facility_type === 'DH' ? 12 : f.facility_type === 'CHC' ? 10 : 8;

      const marker = L.circleMarker([f.lat, f.lng], {
        radius,
        color: selectedFacId === f.id ? '#0ea5e9' : '#0f172a',
        weight: selectedFacId === f.id ? 3.5 : 1.5,
        fillColor: fill,
        fillOpacity: 0.92,
      });

      marker.bindTooltip(
        `<div style="font-size:11px"><strong>${f.name}</strong><br/>Risk Index: <b>${probPct}%</b> (${info.criticalCount} high/crit alerts)<br/>Equity Weight: ${f.equity_weight}x</div>`,
        { direction: 'top' }
      );
      marker.on('click', () => setSelectedFacId(f.id));
      marker.addTo(lg);
    }
  }, [facilities, roadEdges, transfers, facWorstRisk, selectedFacId, selectedMedId]);

  const selectedFac = facilities.find((f) => f.id === selectedFacId) ?? facilities[0];
  const facRisks = risks.filter((r) => r.facility_id === selectedFac?.id).slice(0, 6);
  const facInbound = transfers.filter((t) => t.to_facility_id === selectedFac?.id);
  const facOutbound = transfers.filter((t) => t.from_facility_id === selectedFac?.id);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
              <MapPin className="w-4 h-4 text-cyan-500" />
              District Risk Radar &amp; Live Redistribution Corridors
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Click any facility node for drill-down. Animated cyan arcs show OR-Tools optimal transfers.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5 text-[11px] text-slate-600 dark:text-slate-300">
            <select
              value={selectedMedId}
              onChange={(e) => setSelectedMedId(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-[11px]"
              aria-label="Filter map by medicine"
            >
              <option value="ALL">All Medicines (Exposure Index)</option>
              {uniqueMedicines.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500 inline-block" /> ≥65%</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-amber-500 inline-block" /> 35–64%</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500 inline-block" /> &lt;35%</span>
          </div>
        </div>
        <div ref={mapContainerRef} className="w-full h-[460px]" />
      </div>

      {/* Facility Drill-Down Panel */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm space-y-4 overflow-y-auto max-h-[530px]">
        <div className="flex items-start justify-between gap-2">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-600 dark:text-cyan-400">
              {selectedFac?.facility_type} · Equity {selectedFac?.equity_weight.toFixed(2)}x
            </span>
            <h4 className="text-base font-bold text-slate-900 dark:text-white">
              {selectedFac?.name}
            </h4>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Catchment: {selectedFac?.catchment_population.toLocaleString('en-IN')} · Vehicle Cap: {selectedFac?.vehicle_capacity_units}u
            </p>
          </div>
          <span
            className={`inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full font-medium ${
              selectedFac?.cold_chain_capable
                ? 'bg-cyan-100 text-cyan-800 dark:bg-cyan-950 dark:text-cyan-300'
                : 'bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
            }`}
          >
            <Snowflake className="w-3 h-3" />
            {selectedFac?.cold_chain_capable ? 'Cold-Chain' : 'No Cold-Chain'}
          </span>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {facilities.map((f) => (
            <button
              key={f.id}
              onClick={() => setSelectedFacId(f.id)}
              className={`text-[11px] px-2 py-1 rounded-md border transition ${
                f.id === selectedFac?.id
                  ? 'bg-cyan-600 text-white border-cyan-600'
                  : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
              }`}
            >
              {f.id}
            </button>
          ))}
        </div>

        <div>
          <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2">
            Top Medicine Risks at {selectedFac?.id}
          </h5>
          <div className="space-y-2">
            {facRisks.map((r) => (
              <div
                key={r.medicine_id}
                className="rounded-lg border border-slate-200 dark:border-slate-800 p-2.5 bg-slate-50/70 dark:bg-slate-950/50"
              >
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="text-slate-800 dark:text-slate-100">
                    {r.medicine_name}{' '}
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">
                      {r.ven}
                    </span>
                  </span>
                  <span
                    className={
                      r.risk_level === 'CRITICAL'
                        ? 'text-red-600 dark:text-red-400'
                        : r.risk_level === 'HIGH'
                        ? 'text-amber-600 dark:text-amber-400'
                        : 'text-emerald-600 dark:text-emerald-400'
                    }
                  >
                    {r.days_of_supply}d left
                  </span>
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 flex justify-between">
                  <span>Stock: {r.current_usable_stock}u · Demand: {r.avg_daily_demand}/d</span>
                  <span>14d Risk: {Math.round(r.prob_stockout_14d * 100)}%</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-2">
          <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Active Transfer Flows ({facInbound.length} in / {facOutbound.length} out)
          </h5>
          {facInbound.length === 0 && facOutbound.length === 0 && (
            <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 text-slate-400" />
              No active transfers for this facility in current scenario.
            </div>
          )}
          {facInbound.map((t) => (
            <div key={t.id} className="text-xs rounded-lg bg-emerald-50/80 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-900 p-2">
              <div className="font-semibold text-emerald-800 dark:text-emerald-300 flex items-center gap-1">
                INBOUND <ArrowRight className="w-3 h-3" /> {t.from_facility_id} ({t.eta_hours}h)
              </div>
              <div className="text-slate-600 dark:text-slate-300">
                {t.medicine_name}: <b>{t.approved_quantity ?? t.quantity}u</b> (Batch {t.batch_days_to_expiry}d left)
              </div>
            </div>
          ))}
          {facOutbound.map((t) => (
            <div key={t.id} className="text-xs rounded-lg bg-cyan-50/80 dark:bg-cyan-950/30 border border-cyan-200 dark:border-cyan-900 p-2">
              <div className="font-semibold text-cyan-800 dark:text-cyan-300 flex items-center gap-1">
                OUTBOUND <ArrowRight className="w-3 h-3" /> {t.to_facility_id} ({t.eta_hours}h)
              </div>
              <div className="text-slate-600 dark:text-slate-300">
                {t.medicine_name}: <b>{t.approved_quantity ?? t.quantity}u</b> (Saves {t.expiry_units_saved}u waste)
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
