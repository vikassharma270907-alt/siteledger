import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Flame, Play, Radar } from 'lucide-react';
import type { RiskRadarItem } from '../api';

export interface RiskRadarPanelProps {
  items: RiskRadarItem[];
  baselineHandoverDay: number;
  onSelectMaterial?: (materialId: string) => void;
}

interface RadarTooltipProps {
  active?: boolean;
  payload?: Array<{ payload?: RiskRadarItem }>;
}

function RadarTooltip({ active, payload }: RadarTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const item = payload[0]?.payload;
  if (!item) return null;

  return (
    <div className="rounded-md border border-slate-700 bg-[#0B0F17] px-3 py-2 text-xs shadow-xl">
      <div className="flex items-center gap-2 font-mono font-semibold text-slate-100">
        <span>{item.material_id}</span>
        {item.silent_killer_flag && (
          <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-[10px] text-red-400">
            SILENT KILLER
          </span>
        )}
      </div>
      <div className="mt-0.5 text-slate-300">{item.material_name}</div>
      <div className="mt-1.5 grid grid-cols-2 gap-x-4 gap-y-0.5 font-mono text-[11px] text-slate-400 tabular-nums">
        <span>Risk Score:</span>
        <span className="text-right text-amber-300">
          {item.risk_score.toFixed(2)}
        </span>
        <span>Breaking Point:</span>
        <span className="text-right text-slate-200">
          {item.breaking_point_days}d
        </span>
        <span>ETA / ROJ:</span>
        <span className="text-right text-slate-200">
          D{item.eta_day} / D{item.roj_day}
        </span>
        <span>Confidence:</span>
        <span className="text-right text-slate-200">
          {Math.round(item.confidence * 100)}%
        </span>
      </div>
    </div>
  );
}

export function RiskRadarPanel({
  items,
  baselineHandoverDay,
  onSelectMaterial,
}: RiskRadarPanelProps) {
  const silentKillersCount = items.filter((i) => i.silent_killer_flag).length;

  return (
    <div className="space-y-5">
      {/* Header Summary */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-[#111827] p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-md border border-amber-500/30 bg-amber-500/10 text-amber-400">
            <Radar className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-100">
              Breaking-Point Risk Radar (Baseline Day{' '}
              {baselineHandoverDay > 0 ? baselineHandoverDay : '—'})
            </h2>
            <p className="font-mono text-xs text-slate-400">
              RiskScore = (1 - confidence) × (100 / breaking_point_days) ·
              Silent Killer threshold &gt; 4.00
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3 font-mono text-xs tabular-nums">
          <span className="rounded border border-slate-700 bg-[#0B0F17] px-2.5 py-1 text-slate-300">
            Materials Ranked: {items.length}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 font-semibold ${
              silentKillersCount > 0
                ? 'border-red-500/40 bg-red-500/15 text-red-400'
                : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-400'
            }`}
          >
            <Flame className="h-3.5 w-3.5" />
            {silentKillersCount} Silent Killer(s)
          </span>
        </div>
      </div>

      {/* Recharts Horizontal BarChart */}
      <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Material Vulnerability Ranking (Click bar or table row to simulate)
          </h3>
          <div className="flex items-center gap-3 font-mono text-[11px]">
            <span className="inline-flex items-center gap-1.5 text-red-400">
              <span className="h-2.5 w-2.5 rounded-xs bg-[#EF4444]" />
              Score &ge; 5.0
            </span>
            <span className="inline-flex items-center gap-1.5 text-amber-400">
              <span className="h-2.5 w-2.5 rounded-xs bg-[#F59E0B]" />
              Silent Killer (&gt; 4.0)
            </span>
            <span className="inline-flex items-center gap-1.5 text-emerald-400">
              <span className="h-2.5 w-2.5 rounded-xs bg-[#10B981]" />
              Buffered (&le; 4.0)
            </span>
          </div>
        </div>

        {items.length === 0 ? (
          <div className="py-12 text-center text-xs text-slate-400">
            No Risk Radar items loaded yet.
          </div>
        ) : (
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={items}
                layout="vertical"
                margin={{ top: 26, right: 28, left: 16, bottom: 8 }}
              >
                <CartesianGrid
                  stroke="#1E293B"
                  strokeDasharray="3 3"
                  horizontal={false}
                />
                <XAxis
                  type="number"
                  domain={[0, 'dataMax + 0.6']}
                  stroke="#94A3B8"
                  tick={{ fill: '#94A3B8', fontSize: 11, fontFamily: 'monospace' }}
                />
                <YAxis
                  type="category"
                  dataKey="material_id"
                  width={108}
                  stroke="#94A3B8"
                  tick={{ fill: '#E2E8F0', fontSize: 11, fontFamily: 'monospace' }}
                />
                <Tooltip
                  content={<RadarTooltip />}
                  cursor={{ fill: 'rgba(148, 163, 184, 0.08)' }}
                />
                <ReferenceLine
                  x={4.0}
                  stroke="#F59E0B"
                  strokeDasharray="4 4"
                  label={{
                    value: '4.0 Threshold',
                    position: 'top',
                    fill: '#F59E0B',
                    fontSize: 10,
                  }}
                />
                <Bar
                  isAnimationActive={false}
                  dataKey="risk_score"
                  radius={[0, 4, 4, 0]}
                  barSize={22}
                  onClick={(_entry, index) => {
                    const target = items[index];
                    if (target && onSelectMaterial) {
                      onSelectMaterial(target.material_id);
                    }
                  }}
                  className={onSelectMaterial ? 'cursor-pointer' : undefined}
                >
                  {items.map((item) => {
                    const fill =
                      item.risk_score >= 5.0
                        ? '#EF4444'
                        : item.silent_killer_flag
                          ? '#F59E0B'
                          : '#10B981';
                    return <Cell key={item.material_id} fill={fill} />;
                  })}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Clickable Table */}
      <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 font-mono text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-3">Material</th>
                <th className="py-2 px-3">PO / CSI</th>
                <th className="py-2 px-3">Act</th>
                <th className="py-2 px-3 text-right">ETA Day</th>
                <th className="py-2 px-3 text-right">ROJ Day</th>
                <th className="py-2 px-3 text-right">Breaking Point</th>
                <th className="py-2 px-3 text-right">Confidence</th>
                <th className="py-2 px-3 text-right">Risk Score</th>
                <th className="py-2 pl-3 text-right">Status / Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80 font-mono tabular-nums">
              {items.map((item) => (
                <tr
                  key={item.material_id}
                  onClick={() => onSelectMaterial?.(item.material_id)}
                  className={`transition ${
                    onSelectMaterial
                      ? 'cursor-pointer hover:bg-slate-800/60'
                      : ''
                  } ${item.silent_killer_flag ? 'bg-red-950/15' : ''}`}
                >
                  <td className="py-2.5 pr-3">
                    <div className="font-semibold text-slate-100">
                      {item.material_id}
                    </div>
                    <div className="font-sans text-[11px] text-slate-400">
                      {item.material_name}
                    </div>
                  </td>
                  <td className="py-2.5 px-3 text-slate-300">
                    <div>{item.po_id}</div>
                    <div className="text-[11px] text-slate-500">
                      CSI {item.csi_section}
                    </div>
                  </td>
                  <td className="py-2.5 px-3 text-slate-300">
                    {item.activity_id}
                  </td>
                  <td className="py-2.5 px-3 text-right text-slate-300">
                    D{item.eta_day}
                  </td>
                  <td className="py-2.5 px-3 text-right text-slate-300">
                    D{item.roj_day}
                  </td>
                  <td className="py-2.5 px-3 text-right font-semibold text-amber-300">
                    {item.breaking_point_days}d
                  </td>
                  <td className="py-2.5 px-3 text-right text-slate-200">
                    {Math.round(item.confidence * 100)}%
                  </td>
                  <td
                    className={`py-2.5 px-3 text-right font-bold ${
                      item.silent_killer_flag
                        ? 'text-red-400'
                        : 'text-emerald-400'
                    }`}
                  >
                    {item.risk_score.toFixed(2)}
                  </td>
                  <td className="py-2.5 pl-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      {item.silent_killer_flag ? (
                        <span className="rounded border border-red-500/40 bg-red-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-red-300">
                          SILENT KILLER
                        </span>
                      ) : (
                        <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] text-emerald-300">
                          WATCH
                        </span>
                      )}
                      {onSelectMaterial && (
                        <span className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[10px] text-amber-300">
                          <Play className="h-2.5 w-2.5" />
                          Sim
                        </span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
