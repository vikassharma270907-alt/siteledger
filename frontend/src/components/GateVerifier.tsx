import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  EyeOff,
  FileText,
  Image as ImageIcon,
  ShieldAlert,
  ShieldCheck,
  Upload,
  Zap,
} from 'lucide-react';
import { getMediaUrl } from '../api';
import { FallbackNotice } from './FallbackNotice';
import type {
  CascadeResult,
  DeliveryVerificationResult,
  FieldDiffSeverity,
  FixtureSummary,
  VerificationVerdict,
} from '../api';

export interface GateVerifierProps {
  mode: 'hybrid' | 'offline';
  fixtures: FixtureSummary[];
  result: DeliveryVerificationResult | null;
  loading: boolean;
  onVerify: (params: {
    fixtureId?: string;
    file?: File;
    receivingBay: string;
    projectId?: string;
  }) => Promise<void>;
  onJumpToCascade: (cascade: CascadeResult) => void;
}

const RECEIVING_BAYS = ['Bay A', 'Bay B', 'Bay C', 'Bay D'] as const;

const CONFIDENCE_THRESHOLD = 0.78;

function formatUsd(amount: number): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(amount);
}

function verdictStyle(verdict: VerificationVerdict): {
  banner: string;
  badge: string;
  label: string;
} {
  switch (verdict) {
    case 'MATCH':
      return {
        banner: 'border-emerald-500/50 bg-emerald-500/10 text-emerald-200',
        badge: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
        label: 'COMPLIANT MATCH',
      };
    case 'REVIEW':
      return {
        banner: 'border-amber-500/50 bg-amber-500/10 text-amber-200',
        badge: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
        label: 'HUMAN REVIEW REQUIRED',
      };
    case 'HOLD':
      return {
        banner: 'border-red-500/50 bg-red-500/10 text-red-200',
        badge: 'bg-red-500/20 text-red-300 border-red-500/40',
        label: 'HOLD — QUARANTINE AT GATE',
      };
    case 'UNMATCHED':
      return {
        banner: 'border-red-500/50 bg-red-500/10 text-red-200',
        badge: 'bg-red-500/20 text-red-300 border-red-500/40',
        label: 'UNMATCHED VENDOR / PO',
      };
    case 'CONFLICT':
      return {
        banner: 'border-red-500/50 bg-red-500/10 text-red-200',
        badge: 'bg-red-500/20 text-red-300 border-red-500/40',
        label: 'EVIDENCE CONFLICT',
      };
  }
}

function severityBadgeClass(severity: FieldDiffSeverity): string {
  switch (severity) {
    case 'MATCH':
      return 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300';
    case 'REVIEW':
      return 'border-amber-500/40 bg-amber-500/15 text-amber-300';
    case 'HOLD':
    case 'UNMATCHED':
    case 'CONFLICT':
      return 'border-red-500/40 bg-red-500/15 text-red-300';
    case 'INFO':
      return 'border-slate-600 bg-slate-800 text-slate-300';
  }
}

export function GateVerifier({
  mode,
  fixtures,
  result,
  loading,
  onVerify,
  onJumpToCascade,
}: GateVerifierProps) {
  const photoFixtures = useMemo(
    () => fixtures.filter((item) => item.kind === 'photo'),
    [fixtures],
  );

  const [selectedFixtureId, setSelectedFixtureId] = useState<string>('FIX-01');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [receivingBay, setReceivingBay] = useState<string>('Bay A');
  const [dragActive, setDragActive] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const localPreviewUrl = useMemo(() => {
    if (!selectedFile) {
      return null;
    }
    return URL.createObjectURL(selectedFile);
  }, [selectedFile]);

  useEffect(() => {
    return () => {
      if (localPreviewUrl) {
        URL.revokeObjectURL(localPreviewUrl);
      }
    };
  }, [localPreviewUrl]);

  const handleSelectFile = (file: File | null) => {
    if (!file) {
      return;
    }
    setErrorMsg(null);
    setSelectedFile(file);
    setSelectedFixtureId('');
  };

  const runVerification = async (params: {
    fixtureId?: string;
    file?: File;
    bay: string;
  }) => {
    setErrorMsg(null);
    try {
      const projectId =
        params.fixtureId === 'FIX-08' ? 'holdout_chiller_ch01' : undefined;
      await onVerify({
        fixtureId: params.fixtureId,
        file: params.file,
        receivingBay: params.bay,
        projectId,
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Verification failed.');
    }
  };

  const handleFixtureClick = (fixture: FixtureSummary) => {
    if (loading) {
      return;
    }
    setSelectedFile(null);
    setSelectedFixtureId(fixture.fixture_id);
    const bay = fixture.default_bay || 'Bay A';
    setReceivingBay(bay);
    void runVerification({ fixtureId: fixture.fixture_id, bay });
  };

  const handleVerifySubmit = () => {
    if (loading) {
      return;
    }
    if (selectedFile) {
      void runVerification({ file: selectedFile, bay: receivingBay });
      return;
    }
    const targetFixture =
      selectedFixtureId || photoFixtures[0]?.fixture_id || 'FIX-01';
    setSelectedFixtureId(targetFixture);
    void runVerification({ fixtureId: targetFixture, bay: receivingBay });
  };

  const vStyle = result ? verdictStyle(result.verdict) : null;
  const confidencePct = result
    ? Math.max(0, Math.min(100, result.confidence * 100))
    : 0;
  const redactedUrl =
    result?.redacted_image_id ? getMediaUrl(result.redacted_image_id) : null;

  return (
    <div className="space-y-6">
      {/* Intake & Fixture Controls */}
      <section className="rounded-xl border border-slate-800 bg-[#111827] p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold tracking-tight text-slate-100">
              Receiving Gate Photo Verifier
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Local YuNet face redaction + ShockWatch HSV + RapidOCR/QR{' '}
              {mode === 'hybrid'
                ? '+ gated Gemini structured extraction'
                : '($0.00 offline deterministic)'}
            </p>
          </div>
          <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 font-mono text-xs text-slate-300">
            MODE: {mode.toUpperCase()}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Drag-and-drop Photo Uploader */}
          <div className="lg:col-span-5">
            <div
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                setDragActive(false);
              }}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                const dropped = e.dataTransfer.files?.[0];
                if (dropped) {
                  handleSelectFile(dropped);
                }
              }}
              className={`flex min-h-[168px] cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed p-4 text-center transition-colors ${
                dragActive
                  ? 'border-amber-400 bg-amber-500/10'
                  : 'border-slate-700 bg-[#0B0F17] hover:border-slate-500'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0] ?? null;
                  handleSelectFile(file);
                }}
              />
              {localPreviewUrl && selectedFile ? (
                <div className="flex w-full items-center gap-3 text-left">
                  <img
                    src={localPreviewUrl}
                    alt="Selected gate upload preview"
                    className="h-24 w-32 rounded border border-slate-700 object-cover"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-mono text-xs font-medium text-emerald-300">
                      {selectedFile.name}
                    </div>
                    <div className="mt-1 font-mono text-xs text-slate-400 tabular-nums">
                      {(selectedFile.size / 1024).toFixed(1)} KB
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedFile(null);
                      }}
                      className="mt-2 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-xs text-slate-300 hover:bg-slate-700"
                    >
                      Clear Upload
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  <Upload className="mb-2 h-6 w-6 text-amber-400" />
                  <p className="text-sm font-medium text-slate-200">
                    Drop gate crate / label photo or click to browse
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    PNG / JPG — processed locally by OpenCV YuNet before any VLM call
                  </p>
                </>
              )}
            </div>
          </div>

          {/* 1-Click Fixtures + Bay Selector + Verify */}
          <div className="flex flex-col justify-between gap-4 lg:col-span-7">
            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
                  1-Click Synthetic Gate Fixtures
                </span>
                <span className="font-mono text-xs text-slate-500 tabular-nums">
                  {photoFixtures.length} fixtures loaded
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {photoFixtures.map((fix) => {
                  const isActive =
                    !selectedFile && selectedFixtureId === fix.fixture_id;
                  return (
                    <button
                      key={fix.fixture_id}
                      type="button"
                      disabled={loading}
                      onClick={() => handleFixtureClick(fix)}
                      title={fix.description}
                      className={`flex flex-col items-start rounded-lg border px-2.5 py-2 text-left transition-colors disabled:opacity-50 ${
                        isActive
                          ? 'border-amber-500/70 bg-amber-500/10 text-amber-200'
                          : 'border-slate-800 bg-[#0B0F17] text-slate-300 hover:border-slate-600 hover:bg-slate-900'
                      }`}
                    >
                      <div className="flex w-full items-center justify-between gap-1">
                        <span className="font-mono text-xs font-semibold">
                          {fix.fixture_id}
                        </span>
                        {fix.expected_verdict && (
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                            {fix.expected_verdict}
                          </span>
                        )}
                      </div>
                      <span className="mt-1 line-clamp-1 text-[11px] text-slate-400">
                        {fix.title.replace(`${fix.fixture_id}: `, '')}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex flex-wrap items-end gap-3 border-t border-slate-800 pt-3">
              <div>
                <label
                  htmlFor="gate-receiving-bay"
                  className="mb-1 block text-xs font-medium text-slate-400"
                >
                  Receiving Bay
                </label>
                <select
                  id="gate-receiving-bay"
                  value={receivingBay}
                  onChange={(e) => setReceivingBay(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-[#0B0F17] px-3 py-2 font-mono text-sm text-slate-100 focus:border-amber-500 focus:outline-none"
                >
                  {RECEIVING_BAYS.map((bay) => (
                    <option key={bay} value={bay}>
                      {bay}
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="button"
                disabled={loading}
                onClick={handleVerifySubmit}
                className="inline-flex items-center gap-2 rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-slate-950 transition-colors hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <ShieldCheck className="h-4 w-4" />
                {loading ? 'Verifying Gate Evidence...' : 'Verify Gate Delivery'}
              </button>
            </div>
          </div>
        </div>

        {errorMsg && (
          <div className="mt-4 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-200">
            {errorMsg}
          </div>
        )}
      </section>

      {/* Empty State */}
      {!result && !loading && (
        <div className="rounded-xl border border-dashed border-slate-800 bg-[#111827]/60 p-10 text-center">
          <ImageIcon className="mx-auto mb-3 h-8 w-8 text-slate-600" />
          <p className="text-sm font-medium text-slate-300">
            Select a gate fixture (`FIX-01`–`FIX-08`, `FIX-10`) or upload a photo to run deterministic verification.
          </p>
        </div>
      )}

      {/* Results View */}
      {result && vStyle && (
        <div className="space-y-6">
          {/* Verdict Banner + ShockWatch + Telemetry */}
          <section className={`rounded-xl border p-5 ${vStyle.banner}`}>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span
                    className={`rounded-md border px-2.5 py-0.5 font-mono text-xs font-bold tracking-wider ${vStyle.badge}`}
                  >
                    {result.verdict}
                  </span>
                  <span className="text-sm font-semibold">{vStyle.label}</span>
                  {/* ShockWatch Impact Pill */}
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-xs font-semibold ${
                      result.shockwatch_triggered
                        ? 'border-red-500 bg-red-500/20 text-red-200'
                        : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    }`}
                  >
                    <Zap className="h-3.5 w-3.5" />
                    SHOCKWATCH:{' '}
                    {result.shockwatch_triggered ? 'TRIGGERED' : 'CLEAR'}
                  </span>
                  {/* Human Gate Indicator */}
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-xs ${
                      result.needs_human
                        ? 'border-amber-500/50 bg-amber-500/15 text-amber-200'
                        : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    }`}
                  >
                    {result.needs_human ? (
                      <>
                        <AlertTriangle className="h-3.5 w-3.5" />
                        NEEDS HUMAN GATE
                      </>
                    ) : (
                      <>
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        NO ESCALATION
                      </>
                    )}
                  </span>
                </div>

                {result.recommended_action && (
                  <p className="text-sm text-slate-200">
                    {result.recommended_action}
                  </p>
                )}

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pt-1 font-mono text-xs text-slate-300/90 tabular-nums">
                  <span>OBS: {result.observation_id}</span>
                  <span>PO: {result.po_id ?? 'UNMATCHED'}</span>
                  <span>MAT: {result.material_id ?? 'N/A'}</span>
                  <span>PROJECT: {result.project_id}</span>
                  <span>THREAD: {result.thread_id}</span>
                </div>
              </div>

              {/* Real Run Telemetry */}
              <div className="flex flex-wrap gap-2">
                <div className="rounded-lg border border-slate-700/80 bg-[#0B0F17]/90 px-3 py-1.5 font-mono text-xs tabular-nums">
                  <div className="text-[10px] uppercase text-slate-400">
                    Mode Used
                  </div>
                  <div className="font-semibold text-slate-100">
                    {result.mode_used}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-700/80 bg-[#0B0F17]/90 px-3 py-1.5 font-mono text-xs tabular-nums">
                  <div className="text-[10px] uppercase text-slate-400">
                    Latency
                  </div>
                  <div className="font-semibold text-slate-100">
                    {result.latency_ms.toFixed(1)} ms
                  </div>
                </div>
                <div className="rounded-lg border border-slate-700/80 bg-[#0B0F17]/90 px-3 py-1.5 font-mono text-xs tabular-nums">
                  <div className="text-[10px] uppercase text-slate-400">
                    Est. Cost
                  </div>
                  <div className="font-semibold text-emerald-300">
                    ${result.estimated_cost_usd.toFixed(4)}
                  </div>
                </div>
              </div>
            </div>
            {result.fallback_reason && <FallbackNotice reason={result.fallback_reason} />}
          </section>

          {/* Local Privacy Guard + Calibrated Confidence */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Local Privacy Guard Panel */}
            <section className="rounded-xl border border-slate-800 bg-[#111827] p-5 lg:col-span-6">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                  <EyeOff className="h-4 w-4 text-amber-400" />
                  Local Privacy Guard (OpenCV YuNet)
                </h3>
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full border px-2.5 py-0.5 font-mono text-xs tabular-nums ${
                      result.faces_redacted > 0
                        ? 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                        : 'border-slate-700 bg-slate-800 text-slate-300'
                    }`}
                  >
                    faces_redacted: {result.faces_redacted}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-xs ${
                      result.privacy_blocked
                        ? 'border-red-500/50 bg-red-500/15 text-red-300'
                        : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    }`}
                  >
                    {result.privacy_blocked ? (
                      <>
                        <ShieldAlert className="h-3.5 w-3.5" />
                        privacy_blocked: TRUE
                      </>
                    ) : (
                      <>
                        <ShieldCheck className="h-3.5 w-3.5" />
                        privacy_blocked: FALSE
                      </>
                    )}
                  </span>
                </div>
              </div>

              {redactedUrl ? (
                <div className="overflow-hidden rounded-lg border border-slate-800 bg-[#0B0F17]">
                  <img
                    src={redactedUrl}
                    alt={`Redacted gate evidence ${result.redacted_image_id}`}
                    className="max-h-72 w-full object-contain"
                  />
                  <div className="flex items-center justify-between border-t border-slate-800 px-3 py-1.5 font-mono text-[11px] text-slate-400">
                    <span>Media ID: {result.redacted_image_id}</span>
                    <span>
                      {result.faces_redacted > 0
                        ? 'Gaussian blur applied locally'
                        : 'No unredacted faces'}
                    </span>
                  </div>
                </div>
              ) : (
                <div className="flex h-48 items-center justify-center rounded-lg border border-dashed border-slate-800 bg-[#0B0F17] text-xs text-slate-500">
                  No redacted preview ID returned
                </div>
              )}
            </section>

            {/* Calibrated Confidence Bar */}
            <section className="rounded-xl border border-slate-800 bg-[#111827] p-5 lg:col-span-6">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-100">
                  Calibrated Confidence Score
                </h3>
                <div className="font-mono text-lg font-bold text-slate-100 tabular-nums">
                  {result.confidence.toFixed(3)}{' '}
                  <span className="text-xs font-normal text-slate-400">
                    ({confidencePct.toFixed(1)}%)
                  </span>
                </div>
              </div>

              <div className="relative mb-2 pt-5">
                {/* 0.78 Threshold Label */}
                <div
                  className="absolute top-0 -translate-x-1/2 font-mono text-[11px] font-semibold text-amber-400 tabular-nums"
                  style={{ left: `${CONFIDENCE_THRESHOLD * 100}%` }}
                >
                  0.78 Gate
                </div>
                <div className="relative h-4 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full transition-all ${
                      result.confidence >= CONFIDENCE_THRESHOLD
                        ? 'bg-emerald-500'
                        : result.confidence >= 0.5
                          ? 'bg-amber-500'
                          : 'bg-red-500'
                    }`}
                    style={{ width: `${confidencePct}%` }}
                  />
                  {/* Explicit 0.78 auto-escalate threshold line */}
                  <div
                    role="img"
                    aria-label="0.78 auto-escalate threshold"
                    className="absolute inset-y-0 w-0.5 bg-amber-300 shadow-[0_0_8px_rgba(245,158,11,0.9)]"
                    style={{ left: `${CONFIDENCE_THRESHOLD * 100}%` }}
                  />
                </div>
                <div className="mt-1 flex justify-between font-mono text-[10px] text-slate-500 tabular-nums">
                  <span>0.00</span>
                  <span>0.50</span>
                  <span>0.78 threshold</span>
                  <span>0.99 max</span>
                </div>
              </div>

              <div className="mt-4">
                <div className="mb-1.5 text-xs font-medium uppercase tracking-wider text-slate-400">
                  Confidence Reasons
                </div>
                <ul className="space-y-1.5">
                  {result.confidence_reasons.map((reason, idx) => (
                    <li
                      key={`${idx}-${reason}`}
                      className="rounded border border-slate-800 bg-[#0B0F17] px-3 py-1.5 font-mono text-xs text-slate-300"
                    >
                      {reason}
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          </div>

          {/* Cascade Summary Card if present */}
          {result.cascade && (
            <section className="rounded-xl border border-amber-500/40 bg-amber-500/5 p-5">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-amber-400">
                    Triggered CPM Delay Cascade
                  </div>
                  <div className="mt-1 flex flex-wrap items-baseline gap-x-5 gap-y-1">
                    <span className="font-mono text-lg font-bold text-slate-100 tabular-nums">
                      Day {result.cascade.baseline_handover_day} → Day{' '}
                      {result.cascade.new_handover_day}
                    </span>
                    <span className="font-mono text-sm font-semibold text-red-400 tabular-nums">
                      +{result.cascade.net_slip_days}d Net Slip
                    </span>
                    <span className="font-mono text-sm font-semibold text-amber-300 tabular-nums">
                      Exposure: {formatUsd(result.cascade.financial_exposure_usd)}
                    </span>
                    <span className="font-mono text-sm font-semibold text-emerald-300 tabular-nums">
                      Net Savings: {formatUsd(result.cascade.net_savings_usd)}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-300">
                    {result.cascade.best_recovery_summary}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    if (result.cascade) {
                      onJumpToCascade(result.cascade);
                    }
                  }}
                  className="inline-flex items-center gap-2 rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-slate-950 transition-colors hover:bg-amber-400"
                >
                  Open Cascade Gantt
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </section>
          )}

          {/* Field Diff Comparison Table */}
          <section className="rounded-xl border border-slate-800 bg-[#111827] p-5">
            <h3 className="mb-3 text-sm font-semibold text-slate-100">
              Field Diff Comparison
            </h3>
            {result.field_diffs.length === 0 ? (
              <p className="text-xs text-slate-400">No field diffs recorded.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 font-mono text-[11px] uppercase text-slate-400">
                      <th className="px-3 py-2">Field</th>
                      <th className="px-3 py-2">Expected</th>
                      <th className="px-3 py-2">Observed</th>
                      <th className="px-3 py-2">Severity</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70 font-mono tabular-nums">
                    {result.field_diffs.map((diff, idx) => (
                      <tr key={`${diff.field}-${idx}`} className="hover:bg-slate-900/50">
                        <td className="px-3 py-2.5 font-semibold text-slate-200">
                          {diff.field}
                        </td>
                        <td className="px-3 py-2.5 text-slate-300">
                          {diff.expected ?? '—'}
                        </td>
                        <td className="px-3 py-2.5 text-slate-100">
                          {diff.observed ?? '—'}
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`inline-block rounded border px-2 py-0.5 text-[11px] font-semibold ${severityBadgeClass(
                              diff.severity,
                            )}`}
                          >
                            {diff.severity}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Verbatim Citation Cards */}
          <section className="rounded-xl border border-slate-800 bg-[#111827] p-5">
            <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-100">
              <FileText className="h-4 w-4 text-amber-400" />
              Verbatim Source Citations ({result.citations.length})
            </h3>
            {result.citations.length === 0 ? (
              <p className="text-xs text-slate-400">No citations recorded.</p>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {result.citations.map((cit, idx) => (
                  <div
                    key={`${cit.document}-${idx}`}
                    className="rounded-lg border border-slate-800 bg-[#0B0F17] p-3.5"
                  >
                    <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-semibold text-amber-300">
                        {cit.kind}
                      </span>
                      <span className="text-slate-400 tabular-nums">
                        doc: {cit.document}
                        {cit.page !== null ? ` · p.${cit.page}` : ''}
                        {cit.line !== null ? ` · ln.${cit.line}` : ''}
                      </span>
                    </div>
                    <blockquote className="rounded border-l-2 border-amber-500/60 bg-slate-900/70 px-3 py-2 font-mono text-xs text-slate-200">
                      {cit.quote}
                    </blockquote>
                    {cit.bbox && (
                      <div className="mt-2 font-mono text-[11px] text-slate-500 tabular-nums">
                        bbox: [{cit.bbox.join(', ')}]
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
