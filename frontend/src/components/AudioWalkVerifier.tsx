import { useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  FileAudio,
  FileText,
  Mic,
  Upload,
} from 'lucide-react';
import { getMediaUrl } from '../api';
import { FallbackNotice } from './FallbackNotice';
import type {
  CascadeResult,
  FixtureSummary,
  SiteWalkResult,
} from '../api';

export interface AudioWalkVerifierProps {
  mode: 'hybrid' | 'offline';
  fixtures: FixtureSummary[];
  result: SiteWalkResult | null;
  loading: boolean;
  onVerify: (params: {
    fixtureId?: string;
    file?: File;
    zoneId: string;
    speakerRole: string;
  }) => Promise<void>;
  onJumpToCascade: (cascade: CascadeResult) => void;
}

function formatUsd(amount: number): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(amount);
}

function formatSecTimestamp(sec: number): string {
  const whole = Math.max(0, Math.floor(sec));
  const mins = Math.floor(whole / 60);
  const rem = whole % 60;
  return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

export function AudioWalkVerifier({
  mode,
  fixtures,
  result,
  loading,
  onVerify,
  onJumpToCascade,
}: AudioWalkVerifierProps) {
  const audioFixtures = useMemo(
    () => fixtures.filter((item) => item.kind === 'audio'),
    [fixtures],
  );

  const [zoneId, setZoneId] = useState<string>('Zone-GenYard');
  const [speakerRole, setSpeakerRole] = useState<string>('ROLE-SUPT-01');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const runAudioVerify = async (params: {
    fixtureId?: string;
    file?: File;
  }) => {
    setErrorMsg(null);
    try {
      await onVerify({
        fixtureId: params.fixtureId,
        file: params.file,
        zoneId: zoneId.trim() || 'Zone-GenYard',
        speakerRole: speakerRole.trim() || 'ROLE-SUPT-01',
      });
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : 'Site-walk verification failed.',
      );
    }
  };

  const handleFixtureTrigger = (fixtureId: string) => {
    if (loading) {
      return;
    }
    setSelectedFile(null);
    void runAudioVerify({ fixtureId });
  };

  const handleUploadSubmit = () => {
    if (loading) {
      return;
    }
    if (selectedFile) {
      void runAudioVerify({ file: selectedFile });
      return;
    }
    const fallbackId = audioFixtures[0]?.fixture_id ?? 'FIX-09';
    void runAudioVerify({ fixtureId: fallbackId });
  };

  return (
    <div className="space-y-6">
      {/* Audio Intake & Player */}
      <section className="rounded-xl border border-slate-800 bg-[#111827] p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold tracking-tight text-slate-100">
              Site-Walk Audio Conflict Verifier
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Extracts timestamped spoken schedule/PO risks and simulates CPM
              cascades using synthetic site-walk audio &amp; anonymized role IDs.
            </p>
          </div>
          <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 font-mono text-xs text-slate-300">
            MODE: {mode.toUpperCase()}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Upload + 1-click Trigger */}
          <div className="space-y-4 lg:col-span-6">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={loading}
                onClick={() => handleFixtureTrigger('FIX-09')}
                className="inline-flex items-center gap-2 rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-slate-950 transition-colors hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Mic className="h-4 w-4" />
                {loading ? 'Analyzing Audio...' : 'FIX-09 (Gen-Set G-04)'}
              </button>

              {audioFixtures
                .filter((f) => f.fixture_id !== 'FIX-09')
                .map((fix) => (
                  <button
                    key={fix.fixture_id}
                    type="button"
                    disabled={loading}
                    onClick={() => handleFixtureTrigger(fix.fixture_id)}
                    className="rounded-lg border border-slate-700 bg-[#0B0F17] px-3 py-2 font-mono text-xs text-slate-200 hover:border-amber-500/60"
                  >
                    {fix.fixture_id}: {fix.title}
                  </button>
                ))}
            </div>

            <div className="rounded-lg border border-slate-800 bg-[#0B0F17] p-3.5">
              <div className="mb-2 flex items-center justify-between">
                <span className="font-mono text-xs font-medium text-slate-300">
                  Synthetic Site-Walk Audio Preview (FIX-09)
                </span>
                <span className="font-mono text-[11px] text-slate-500">
                  16kHz Mono WAV
                </span>
              </div>
              <audio
                controls
                src={getMediaUrl('FIX-09')}
                className="w-full"
              />
            </div>
          </div>

          {/* Zone, Role, and File Upload */}
          <div className="space-y-4 lg:col-span-6">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="sitewalk-zone-id"
                  className="mb-1 block text-xs font-medium text-slate-400"
                >
                  Site Zone ID
                </label>
                <input
                  id="sitewalk-zone-id"
                  type="text"
                  value={zoneId}
                  onChange={(e) => setZoneId(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#0B0F17] px-3 py-2 font-mono text-sm text-slate-100 focus:border-amber-500 focus:outline-none"
                />
              </div>
              <div>
                <label
                  htmlFor="sitewalk-speaker-role"
                  className="mb-1 block text-xs font-medium text-slate-400"
                >
                  Anonymized Speaker Role
                </label>
                <input
                  id="sitewalk-speaker-role"
                  type="text"
                  value={speakerRole}
                  onChange={(e) => setSpeakerRole(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#0B0F17] px-3 py-2 font-mono text-sm text-slate-100 focus:border-amber-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-dashed border-slate-700 bg-[#0B0F17] p-3">
              <input
                ref={fileInputRef}
                type="file"
                accept="audio/*,.wav,.mp3,.m4a,.ogg"
                className="hidden"
                onChange={(e) => {
                  setErrorMsg(null);
                  setSelectedFile(e.target.files?.[0] ?? null);
                }}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Upload className="h-3.5 w-3.5 text-amber-400" />
                Upload Audio File
              </button>
              <span className="min-w-0 flex-1 truncate font-mono text-xs text-slate-400">
                {selectedFile
                  ? `${selectedFile.name} (${(selectedFile.size / 1024).toFixed(1)} KB)`
                  : 'Or select a synthetic WAV/MP3 recording'}
              </span>
              <button
                type="button"
                disabled={loading}
                onClick={handleUploadSubmit}
                className="rounded-lg border border-amber-500/60 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/25 disabled:opacity-50"
              >
                Run Audio Check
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
          <FileAudio className="mx-auto mb-3 h-8 w-8 text-slate-600" />
          <p className="text-sm font-medium text-slate-300">
            Click <span className="font-mono text-amber-300">FIX-09 (Gen-Set G-04)</span> or upload a site-walk audio recording to inspect timestamped delay risks.
          </p>
        </div>
      )}

      {/* Result Section */}
      {result && (
        <div className="space-y-6">
          {/* Status + Real Telemetry */}
          <section className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-md border border-amber-500/50 bg-amber-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-amber-200">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    {result.needs_human
                      ? 'HUMAN GATE PAUSED (RFI DRAFT)'
                      : 'VERIFIED'}
                  </span>
                  <span className="font-mono text-xs text-slate-300 tabular-nums">
                    Confidence: {(result.confidence * 100).toFixed(1)}% (
                    {result.confidence.toFixed(3)})
                  </span>
                </div>
                <div className="flex flex-wrap gap-4 font-mono text-xs text-slate-300">
                  <span>PROJECT: {result.project_id}</span>
                  <span>THREAD: {result.thread_id}</span>
                </div>
              </div>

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

          {/* Timestamped Decision Cards */}
          <section className="rounded-xl border border-slate-800 bg-[#111827] p-5">
            <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Clock className="h-4 w-4 text-amber-400" />
              Timestamped Site-Walk Decisions ({result.decisions.length})
            </h3>
            {result.decisions.length === 0 ? (
              <p className="text-xs text-slate-400">
                No schedule-impacting decisions extracted.
              </p>
            ) : (
              <div className="space-y-3">
                {result.decisions.map((decision, idx) => (
                  <div
                    key={`${decision.target_po ?? 'po'}-${idx}`}
                    className="rounded-lg border border-slate-800 bg-[#0B0F17] p-4"
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2 font-mono text-xs tabular-nums">
                        <span className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 font-semibold text-amber-300">
                          [{formatSecTimestamp(decision.start_sec)} –{' '}
                          {formatSecTimestamp(decision.end_sec)}] (
                          {decision.start_sec.toFixed(1)}s –{' '}
                          {decision.end_sec.toFixed(1)}s)
                        </span>
                        <span className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-slate-200">
                          PO: {decision.target_po ?? 'UNMATCHED'}
                        </span>
                        <span className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-slate-200">
                          MAT: {decision.material_id ?? 'N/A'}
                        </span>
                        <span className="rounded border border-red-500/40 bg-red-500/15 px-2 py-0.5 text-red-300">
                          {decision.conflict_type}
                        </span>
                      </div>
                      <span className="rounded-full border border-red-500/50 bg-red-500/15 px-2.5 py-0.5 font-mono text-xs font-bold text-red-300 tabular-nums">
                        +{decision.estimated_delay_days}d Delay
                      </span>
                    </div>
                    <blockquote className="rounded border-l-2 border-amber-500/60 bg-slate-900/70 px-3 py-2 text-sm text-slate-200">
                      “{decision.quote}”
                    </blockquote>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Triggered CPM Cascade Previews */}
          {result.cascades.length > 0 && (
            <section className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-100">
                Triggered CPM Delay Cascades ({result.cascades.length})
              </h3>
              {result.cascades.map((cascade, idx) => (
                <div
                  key={`${cascade.material_id ?? 'mat'}-${idx}`}
                  className="rounded-xl border border-amber-500/40 bg-amber-500/5 p-5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-amber-300">
                          {cascade.material_id ?? 'MATERIAL'}
                        </span>
                        <span className="font-mono text-xs text-slate-400 tabular-nums">
                          (+{cascade.extra_delay_days}d input delay)
                        </span>
                      </div>
                      <div className="mt-1 flex flex-wrap items-baseline gap-x-5 gap-y-1">
                        <span className="font-mono text-lg font-bold text-slate-100 tabular-nums">
                          Day {cascade.baseline_handover_day} → Day{' '}
                          {cascade.new_handover_day}
                        </span>
                        <span className="font-mono text-sm font-semibold text-red-400 tabular-nums">
                          +{cascade.net_slip_days}d Net Slip
                        </span>
                        <span className="font-mono text-sm font-semibold text-amber-300 tabular-nums">
                          Exposure: {formatUsd(cascade.financial_exposure_usd)}
                        </span>
                        <span className="font-mono text-sm font-semibold text-emerald-300 tabular-nums">
                          Net Savings: {formatUsd(cascade.net_savings_usd)}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-300">
                        {cascade.best_recovery_summary}
                      </p>
                    </div>

                    <button
                      type="button"
                      onClick={() => onJumpToCascade(cascade)}
                      className="inline-flex items-center gap-2 rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-slate-950 transition-colors hover:bg-amber-400"
                    >
                      Open Cascade Gantt
                      <ArrowRight className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))}
            </section>
          )}

          {/* Verbatim Quote Citations */}
          <section className="rounded-xl border border-slate-800 bg-[#111827] p-5">
            <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-100">
              <FileText className="h-4 w-4 text-amber-400" />
              Verbatim Quote Citations ({result.citations.length})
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
                        {cit.audio_timestamp ? ` · ${cit.audio_timestamp}` : ''}
                      </span>
                    </div>
                    <blockquote className="rounded border-l-2 border-amber-500/60 bg-slate-900/70 px-3 py-2 font-mono text-xs text-slate-200">
                      {cit.quote}
                    </blockquote>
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
