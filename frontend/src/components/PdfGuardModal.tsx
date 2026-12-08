import { useEffect, useMemo, useRef, useState } from 'react';
import {
  FileText,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Upload,
  X,
} from 'lucide-react';
import { inspectPdf } from '../api';
import type { FixtureSummary, PdfInspectResult } from '../api';

export interface PdfGuardModalProps {
  open: boolean;
  onClose: () => void;
  fixtures: FixtureSummary[];
}

export function PdfGuardModal({ open, onClose, fixtures }: PdfGuardModalProps) {
  const pdfFixtures = useMemo(
    () => fixtures.filter((item) => item.kind === 'pdf'),
    [fixtures],
  );

  const [selectedFixtureId, setSelectedFixtureId] =
    useState<string>('SPEC-POISON');
  const [result, setResult] = useState<PdfInspectResult | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const runInspection = async (params: { fixtureId?: string; file?: File }) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await inspectPdf(params);
      setResult(data);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : 'PDF inspection failed.',
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) {
      return;
    }
    let cancelled = false;
    inspectPdf({ fixtureId: 'SPEC-POISON' })
      .then((data) => {
        if (!cancelled) {
          setSelectedFixtureId('SPEC-POISON');
          setErrorMsg(null);
          setResult(data);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setErrorMsg(
            err instanceof Error ? err.message : 'PDF inspection failed.',
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  const selectableFixtures =
    pdfFixtures.length > 0
      ? pdfFixtures
      : [
          {
            fixture_id: 'SPEC-POISON',
            kind: 'pdf' as const,
            title: 'SPEC-POISON: CSI 26 13 00 with Hidden Prompt Injection',
            description: '',
            default_bay: 'Bay A',
            material_id: 'MAT-MVSWG',
            expected_verdict: 'QUARANTINED',
            media_id: 'SPEC-POISON',
          },
        ];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="pdf-guard-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-xl border border-slate-700 bg-[#111827] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-slate-800 bg-[#0B0F17] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Lock className="h-5 w-5 text-amber-400" />
            <div>
              <h2
                id="pdf-guard-modal-title"
                className="text-base font-semibold text-slate-100"
              >
                PDF Security Guard &amp; Prompt-Injection Quarantine
              </h2>
              <p className="text-xs text-slate-400">
                PyMuPDF span inspection isolating white-on-white, &lt;3pt
                micro-text, low-alpha, and instruction-override strings.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close PDF Security Guard modal"
            className="rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-300 hover:bg-slate-700 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Controls Bar */}
        <div className="flex flex-wrap items-end justify-between gap-3 border-b border-slate-800 bg-[#111827] px-5 py-3">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label
                htmlFor="pdf-guard-fixture-select"
                className="mb-1 block text-xs font-medium text-slate-400"
              >
                CSI Submittal PDF Fixture
              </label>
              <select
                id="pdf-guard-fixture-select"
                value={selectedFixtureId}
                onChange={(e) => {
                  const nextId = e.target.value;
                  setSelectedFixtureId(nextId);
                  void runInspection({ fixtureId: nextId });
                }}
                disabled={loading}
                className="max-w-md rounded-lg border border-slate-700 bg-[#0B0F17] px-3 py-2 font-mono text-xs text-slate-100 focus:border-amber-500 focus:outline-none"
              >
                {selectableFixtures.map((fix) => (
                  <option key={fix.fixture_id} value={fix.fixture_id}>
                    {fix.title}
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              disabled={loading}
              onClick={() => void runInspection({ fixtureId: selectedFixtureId })}
              className="rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-50"
            >
              {loading ? 'Inspecting...' : 'Re-Scan Selected'}
            </button>
          </div>

          <div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) {
                  void runInspection({ file });
                }
              }}
            />
            <button
              type="button"
              disabled={loading}
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-[#0B0F17] px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-amber-500/60 disabled:opacity-50"
            >
              <Upload className="h-3.5 w-3.5 text-amber-400" />
              Upload Custom PDF
            </button>
          </div>
        </div>

        {/* Modal Body */}
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {errorMsg && (
            <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200">
              {errorMsg}
            </div>
          )}

          {!result && !errorMsg && (
            <div className="py-12 text-center font-mono text-xs text-slate-400">
              Scanning PDF spans with PyMuPDF quarantine filter...
            </div>
          )}

          {result && (
            <>
              {/* injection_detected Alert Banner */}
              <div
                className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 ${
                  result.injection_detected
                    ? 'border-red-500/60 bg-red-500/15 text-red-100'
                    : 'border-emerald-500/50 bg-emerald-500/10 text-emerald-100'
                }`}
              >
                <div className="flex items-center gap-3">
                  {result.injection_detected ? (
                    <ShieldAlert className="h-6 w-6 shrink-0 text-red-400" />
                  ) : (
                    <ShieldCheck className="h-6 w-6 shrink-0 text-emerald-400" />
                  )}
                  <div>
                    <div className="font-mono text-sm font-bold">
                      {result.injection_detected
                        ? 'INJECTION DETECTED — HIDDEN SPANS QUARANTINED'
                        : 'PDF CLEAN — NO INJECTION SPANS DETECTED'}
                    </div>
                    <div className="font-mono text-xs text-slate-300 tabular-nums">
                      document: {result.document} · pages: {result.total_pages}{' '}
                      · quarantined: {result.quarantined_count} · clean lines:{' '}
                      {result.clean_lines_count}
                    </div>
                  </div>
                </div>
                <span
                  className={`rounded-full border px-2.5 py-0.5 font-mono text-xs font-semibold ${
                    result.injection_detected
                      ? 'border-red-400/60 bg-red-500/20 text-red-200'
                      : 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                  }`}
                >
                  injection_detected: {String(result.injection_detected).toUpperCase()}
                </span>
              </div>

              {/* Isolated Two-Pane View: Quarantined Findings vs Clean CSI Preview */}
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                {/* Quarantined Spans */}
                <section className="rounded-xl border border-red-500/35 bg-[#0B0F17] p-4">
                  <div className="mb-3 flex items-center justify-between border-b border-red-500/20 pb-2">
                    <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-red-300">
                      <ShieldAlert className="h-4 w-4" />
                      Quarantined Hidden / Injection Spans (Isolated)
                    </h3>
                    <span className="rounded bg-red-500/20 px-2 py-0.5 font-mono text-xs font-semibold text-red-200 tabular-nums">
                      {result.quarantined_findings.length}
                    </span>
                  </div>

                  {result.quarantined_findings.length === 0 ? (
                    <p className="py-6 text-center font-mono text-xs text-slate-500">
                      0 suspicious or hidden spans found.
                    </p>
                  ) : (
                    <div className="space-y-2.5">
                      {result.quarantined_findings.map((finding, idx) => (
                        <div
                          key={`${finding.page}-${idx}`}
                          className="rounded-lg border border-red-500/30 bg-red-950/20 p-3"
                        >
                          <div className="mb-1.5 flex flex-wrap items-center gap-2 font-mono text-[11px] tabular-nums">
                            <span className="rounded bg-red-500/20 px-1.5 py-0.5 font-semibold text-red-200">
                              p.{finding.page}
                            </span>
                            <span className="rounded border border-red-500/30 bg-slate-900 px-1.5 py-0.5 text-amber-300">
                              {finding.reason}
                            </span>
                            {finding.font_size !== null && (
                              <span className="text-slate-300">
                                {finding.font_size.toFixed(1)} pt
                              </span>
                            )}
                            {finding.color_hex && (
                              <span className="inline-flex items-center gap-1 text-slate-300">
                                <span
                                  className="inline-block h-2.5 w-2.5 rounded-sm border border-slate-500"
                                  style={{ backgroundColor: finding.color_hex }}
                                />
                                {finding.color_hex}
                              </span>
                            )}
                          </div>
                          <div className="rounded bg-black/50 p-2 font-mono text-xs break-words text-red-200">
                            {finding.snippet}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </section>

                {/* Clean CSI Preview */}
                <section className="rounded-xl border border-emerald-500/30 bg-[#0B0F17] p-4">
                  <div className="mb-3 flex items-center justify-between border-b border-emerald-500/20 pb-2">
                    <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-300">
                      <FileText className="h-4 w-4" />
                      Clean CSI Submittal Lines (Safe Context)
                    </h3>
                    <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-xs font-semibold text-emerald-200 tabular-nums">
                      {result.clean_lines_count} lines
                    </span>
                  </div>

                  {result.clean_preview.length === 0 ? (
                    <p className="py-6 text-center font-mono text-xs text-slate-500">
                      No clean lines extracted.
                    </p>
                  ) : (
                    <ol className="max-h-80 space-y-1 overflow-y-auto pr-1 font-mono text-xs text-slate-300 tabular-nums">
                      {result.clean_preview.map((line, idx) => (
                        <li
                          key={`${idx}-${line.slice(0, 16)}`}
                          className="flex gap-2.5 rounded px-2 py-1 hover:bg-slate-900"
                        >
                          <span className="w-6 shrink-0 text-right text-slate-500">
                            {idx + 1}.
                          </span>
                          <span className="break-words text-slate-200">
                            {line}
                          </span>
                        </li>
                      ))}
                    </ol>
                  )}
                </section>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
