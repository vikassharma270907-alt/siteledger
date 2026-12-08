import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  DollarSign,
  Play,
  ShieldCheck,
  TrendingDown,
} from 'lucide-react';
import type { ActivityBar, BaselineResponse, CascadeResult } from '../api';

export interface CascadeGanttProps {
  baseline: BaselineResponse | null;
  cascade: CascadeResult | null;
  onSimulate: (materialId: string, extraDelayDays: number) => Promise<void>;
  loading: boolean;
}

function formatUsd(amount: number): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(amount);
}

export function CascadeGantt({
  baseline,
  cascade,
  onSimulate,
  loading,
}: CascadeGanttProps) {
  const materialOptions = useMemo(() => {
    if (!baseline) return [];
    return Object.entries(baseline.materials).map(([id, mat]) => ({
      id,
      label: `${id} · ${mat.part_tag} — ${mat.csi_title} (ETA Day ${mat.eta})`,
    }));
  }, [baseline]);

  const [selectedMaterial, setSelectedMaterial] = useState<string>('');
  const [extraDelayDays, setExtraDelayDays] = useState<number>(14);
  const [prevCascade, setPrevCascade] = useState<CascadeResult | null>(null);

  if (cascade !== prevCascade) {
    setPrevCascade(cascade);
    if (cascade?.material_id) {
      setSelectedMaterial(cascade.material_id);
      setExtraDelayDays(cascade.extra_delay_days);
    }
  }

  const effectiveMaterial =
    selectedMaterial ||
    (
      materialOptions.find((m) => m.id === 'MAT-MVSWG') ?? materialOptions[0]
    )?.id ||
    '';

  const bars: ActivityBar[] = useMemo(() => {
    if (cascade && cascade.activity_bars.length > 0) {
      return cascade.activity_bars;
    }
    return baseline?.activities ?? [];
  }, [baseline, cascade]);

  const baselineHandoverDay =
    cascade?.baseline_handover_day ?? baseline?.baseline_handover_day ?? 0;
  const currentHandoverDay =
    cascade?.new_handover_day ?? baseline?.baseline_handover_day ?? 0;
  const netSlipDays = cascade?.net_slip_days ?? 0;
  const financialExposure = cascade?.financial_exposure_usd ?? 0;
  const netSavings = cascade?.net_savings_usd ?? 0;
  const unrecoveredDays = cascade?.unrecovered_days ?? 0;
  const assumptionSource =
    cascade?.assumption_source || baseline?.assumption_source || '';

  const maxDay = useMemo(() => {
    const maxFinish = bars.reduce(
      (acc, bar) => Math.max(acc, bar.base_ef, bar.new_ef),
      baselineHandoverDay,
    );
    return Math.max(maxFinish + 6, baselineHandoverDay + 6, 30);
  }, [bars, baselineHandoverDay]);

  const baselineLinePct =
    baselineHandoverDay > 0 ? (baselineHandoverDay / maxDay) * 100 : 0;

  const activeCriticalPath =
    cascade && cascade.new_critical_path.length > 0
      ? cascade.new_critical_path
      : (baseline?.critical_path ?? []);

  const handleRun = async () => {
    if (!effectiveMaterial) return;
    await onSimulate(effectiveMaterial, extraDelayDays);
  };

  if (!baseline && !cascade) {
    return (
      <div className="rounded-lg border border-slate-800 bg-[#111827] p-8 text-center text-sm text-slate-400">
        Loading live CPM baseline schedule from FastAPI...
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate-400">
            <span>Handover Day</span>
            <CalendarClock className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span
              className={`font-mono text-2xl font-bold tabular-nums ${
                netSlipDays > 0 ? 'text-red-400' : 'text-emerald-400'
              }`}
            >
              Day {currentHandoverDay}
            </span>
            <span className="font-mono text-xs text-slate-400 tabular-nums">
              vs Baseline Day {baselineHandoverDay}
            </span>
          </div>
          <div className="mt-1 truncate font-mono text-[11px] text-slate-500">
            {cascade?.material_id
              ? `${cascade.material_id} (+${cascade.extra_delay_days}d supply shift)`
              : 'Immutable Baseline Schedule'}
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate-400">
            <span>Net Slip Days</span>
            <AlertTriangle
              className={`h-4 w-4 ${
                netSlipDays > 0 ? 'text-red-400' : 'text-emerald-400'
              }`}
            />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span
              className={`font-mono text-2xl font-bold tabular-nums ${
                netSlipDays > 0 ? 'text-red-400' : 'text-emerald-400'
              }`}
            >
              {netSlipDays > 0 ? `+${netSlipDays}d` : '0d'}
            </span>
            <span className="text-xs text-slate-400">
              {cascade
                ? `${Object.keys(cascade.slipped_activities).length} activities shifted`
                : 'No active cascade'}
            </span>
          </div>
          <div className="mt-1 truncate font-mono text-[11px] text-slate-500">
            Crit Path: {activeCriticalPath.join(' → ')}
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate-400">
            <span>Financial Exposure</span>
            <DollarSign
              className={`h-4 w-4 ${
                financialExposure > 0 ? 'text-red-400' : 'text-emerald-400'
              }`}
            />
          </div>
          <div className="mt-2 font-mono text-2xl font-bold tabular-nums text-slate-100">
            {formatUsd(financialExposure)}
          </div>
          <div
            className="mt-1 truncate text-[11px] text-slate-400"
            title={assumptionSource}
          >
            {assumptionSource || 'Synthetic project daily delay rate'}
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate-400">
            <span>Recovery Net Savings</span>
            <TrendingDown className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-bold tabular-nums text-emerald-400">
              {formatUsd(netSavings)}
            </span>
            {cascade && (
              <span className="font-mono text-xs text-amber-300 tabular-nums">
                {unrecoveredDays}d unrecovered
              </span>
            )}
          </div>
          <div
            className="mt-1 truncate text-[11px] text-slate-400"
            title={cascade?.best_recovery_summary ?? ''}
          >
            {cascade?.best_recovery_summary ||
              'Select a material delay to evaluate expedite economics'}
          </div>
        </div>
      </div>

      {/* What-If Simulator Controls */}
      <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="grid flex-1 grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label
                htmlFor="cascade-material-select"
                className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-400"
              >
                What-If Material Delay Target
              </label>
              <select
                id="cascade-material-select"
                value={effectiveMaterial}
                onChange={(e) => setSelectedMaterial(e.target.value)}
                className="w-full rounded-md border border-slate-700 bg-[#0B0F17] px-3 py-2 font-mono text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
              >
                {materialOptions.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
                <label htmlFor="cascade-delay-range">Extra Delay Days</label>
                <span className="font-mono text-amber-400 tabular-nums">
                  +{extraDelayDays} days
                </span>
              </div>
              <div className="flex items-center gap-3">
                <input
                  id="cascade-delay-range"
                  type="range"
                  min={0}
                  max={45}
                  value={extraDelayDays}
                  onChange={(e) => setExtraDelayDays(Number(e.target.value))}
                  className="h-2 flex-1 cursor-pointer accent-amber-500"
                />
                <input
                  type="number"
                  min={0}
                  max={180}
                  value={extraDelayDays}
                  onChange={(e) =>
                    setExtraDelayDays(Math.max(0, Number(e.target.value) || 0))
                  }
                  aria-label="Extra delay days numeric input"
                  className="w-20 rounded-md border border-slate-700 bg-[#0B0F17] px-2.5 py-1.5 text-right font-mono text-xs text-slate-100 tabular-nums focus:border-amber-500 focus:outline-none"
                />
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void handleRun()}
            disabled={loading || !effectiveMaterial}
            className="inline-flex items-center justify-center gap-2 rounded-md bg-amber-500 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-slate-950 transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {loading ? 'Simulating...' : 'Run Simulation'}
          </button>
        </div>
      </div>

      {/* 12-Activity CPM Gantt Chart */}
      <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-100">
              CPM Schedule Cascade ({bars.length} Activities)
            </h2>
            <p className="text-xs text-slate-400">
              Dashed ghost bars show immutable baseline ES–EF; solid bars show
              deterministic forward/backward pass shifts.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono">
            <span className="inline-flex items-center gap-1.5 text-slate-300">
              <span className="h-2.5 w-3 rounded-xs border border-dashed border-slate-500 bg-slate-700/30" />
              Baseline Ghost
            </span>
            <span className="inline-flex items-center gap-1.5 text-red-300">
              <span className="h-2.5 w-3 rounded-xs bg-red-500" />
              Critical Path
            </span>
            <span className="inline-flex items-center gap-1.5 text-amber-300">
              <span className="h-2.5 w-3 rounded-xs bg-amber-500" />
              Slipped (Float)
            </span>
            <span className="inline-flex items-center gap-1.5 text-emerald-300">
              <span className="h-2.5 w-3 rounded-xs bg-emerald-500" />
              On Track
            </span>
          </div>
        </div>

        <div className="relative overflow-x-auto">
          <div className="min-w-[780px] space-y-2">
            {/* Day Axis Header */}
            <div className="grid grid-cols-[270px_1fr] items-center gap-3 border-b border-slate-800 pb-2 text-[11px] font-mono text-slate-400">
              <div className="uppercase tracking-wider">Activity / Material</div>
              <div className="relative h-5">
                {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
                  const dayTick = Math.round(maxDay * frac);
                  return (
                    <span
                      key={frac}
                      style={{ left: `${frac * 100}%` }}
                      className="absolute -translate-x-1/2 tabular-nums"
                    >
                      D{dayTick}
                    </span>
                  );
                })}
                {baselineHandoverDay > 0 && (
                  <span
                    style={{ left: `${baselineLinePct}%` }}
                    className="absolute -translate-x-1/2 font-semibold text-amber-400 tabular-nums"
                  >
                    BL D{baselineHandoverDay}
                  </span>
                )}
              </div>
            </div>

            {/* Rows */}
            <div className="relative space-y-1.5">
              {bars.map((bar) => {
                const baseLeftPct = (bar.base_es / maxDay) * 100;
                const baseWidthPct = Math.max((bar.dur / maxDay) * 100, 1.5);
                const newLeftPct = (bar.new_es / maxDay) * 100;
                const newWidthPct = Math.max((bar.dur / maxDay) * 100, 1.5);

                const barColorClass = bar.is_critical
                  ? 'bg-red-500/85 border-red-400 text-red-50'
                  : bar.slip_days > 0
                    ? 'bg-amber-500/85 border-amber-400 text-slate-950'
                    : 'bg-emerald-500/80 border-emerald-400 text-slate-950';

                return (
                  <div
                    key={bar.activity_id}
                    className="grid grid-cols-[270px_1fr] items-center gap-3 rounded-md bg-[#0B0F17]/70 px-2 py-1.5 hover:bg-slate-900/80"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-xs font-bold text-slate-200 tabular-nums">
                          {bar.activity_id}
                        </span>
                        {bar.mat && (
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                            {bar.mat}
                          </span>
                        )}
                        {bar.is_critical && (
                          <span className="rounded bg-red-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-red-400">
                            CRIT
                          </span>
                        )}
                        {bar.slip_days > 0 && (
                          <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-300 tabular-nums">
                            +{bar.slip_days}d
                          </span>
                        )}
                      </div>
                      <div
                        className="truncate text-xs text-slate-400"
                        title={bar.name}
                      >
                        {bar.name}
                      </div>
                    </div>

                    <div className="relative h-7 rounded bg-slate-950/80">
                      {/* Baseline vertical reference line */}
                      {baselineHandoverDay > 0 && (
                        <div
                          style={{ left: `${baselineLinePct}%` }}
                          className="pointer-events-none absolute top-0 bottom-0 z-10 border-l border-dashed border-amber-400/70"
                        />
                      )}

                      {/* Baseline Ghost Bar */}
                      <div
                        style={{
                          left: `${baseLeftPct}%`,
                          width: `${baseWidthPct}%`,
                        }}
                        title={`Baseline ${bar.activity_id}: D${bar.base_es}–D${bar.base_ef} (TF ${bar.base_tf}d)`}
                        className="absolute top-1 bottom-1 rounded border border-dashed border-slate-500/60 bg-slate-700/20"
                      />

                      {/* Current / Shifted Bar */}
                      <div
                        style={{
                          left: `${newLeftPct}%`,
                          width: `${newWidthPct}%`,
                        }}
                        title={`${bar.activity_id} (${bar.name}): D${bar.new_es}–D${bar.new_ef}, Dur ${bar.dur}d, TF ${bar.new_tf}d, Slip +${bar.slip_days}d`}
                        className={`absolute top-1 bottom-1 flex items-center justify-center overflow-hidden rounded border px-1 font-mono text-[10px] font-semibold tabular-nums shadow-xs ${barColorClass}`}
                      >
                        <span className="truncate">
                          D{bar.new_es}–{bar.new_ef}
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* Recovery Options Comparison Table */}
      <div className="rounded-lg border border-slate-800 bg-[#111827] p-4">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-100">
              Deterministic Recovery &amp; Expedite Economics
            </h3>
          </div>
          {cascade && (
            <span className="font-mono text-xs text-slate-400 tabular-nums">
              {cascade.recovery_options.length} ranked option(s)
            </span>
          )}
        </div>

        {!cascade ? (
          <div className="rounded border border-slate-800 bg-[#0B0F17] p-4 text-xs text-slate-400">
            Run a simulation or click a demo scenario (such as S1, S2, S3, or S4)
            to compute deterministic recovery savings.
          </div>
        ) : cascade.recovery_options.length === 0 ? (
          <div className="rounded border border-emerald-900/50 bg-emerald-950/20 p-4 text-xs text-emerald-300">
            {cascade.best_recovery_summary ||
              'Zero critical-path slip — baseline handover preserved without expedite spend.'}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 font-mono text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 px-3 text-right">Recover</th>
                  <th className="py-2 px-3 text-right">Expedite Cost</th>
                  <th className="py-2 px-3 text-right">Avoided Exposure</th>
                  <th className="py-2 px-3 text-right">Net Savings</th>
                  <th className="py-2 px-3 text-right">New Handover</th>
                  <th className="py-2 pl-3 text-right">Unrecovered</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono tabular-nums">
                {cascade.recovery_options.map((opt, idx) => (
                  <tr
                    key={`${opt.material_id}-${opt.recover_days}-${idx}`}
                    className={
                      idx === 0
                        ? 'bg-emerald-950/20 text-slate-100'
                        : 'text-slate-300'
                    }
                  >
                    <td className="py-2.5 pr-3 font-sans">
                      <div className="flex items-center gap-2">
                        {idx === 0 && (
                          <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-400">
                            OPTIMAL
                          </span>
                        )}
                        <span>{opt.action}</span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-right text-amber-300">
                      -{opt.recover_days}d
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-300">
                      {formatUsd(opt.recovery_cost_usd)}
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-200">
                      {formatUsd(opt.avoided_exposure_usd)}
                    </td>
                    <td className="py-2.5 px-3 text-right font-semibold text-emerald-400">
                      {formatUsd(opt.net_savings_usd)}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      <span className="inline-flex items-center gap-1">
                        D{cascade.new_handover_day}
                        <ArrowRight className="h-3 w-3 text-slate-500" />
                        D{opt.resulting_handover_day}
                      </span>
                    </td>
                    <td
                      className={`py-2.5 pl-3 text-right ${
                        opt.unrecovered_days > 0
                          ? 'text-amber-400'
                          : 'text-emerald-400'
                      }`}
                    >
                      {opt.unrecovered_days}d
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
