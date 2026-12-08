import { useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Edit3,
  FileText,
  Lock,
  RefreshCw,
  ShieldCheck,
  X,
  XCircle,
} from 'lucide-react';
import type { ApprovalResult, PendingApprovalItem } from '../api';

export interface ApprovalInboxProps {
  items: PendingApprovalItem[];
  loading: boolean;
  onApprove: (
    threadId: string,
    decision: 'approve' | 'edit' | 'reject',
    notes: string,
  ) => Promise<ApprovalResult | null>;
  onRefresh: () => Promise<void>;
}

const USD_FORMATTER = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 0,
});

function formatUsd(amount: number): string {
  return USD_FORMATTER.format(Number.isFinite(amount) ? amount : 0);
}

function truncateHash(hash: string): string {
  if (hash.length <= 16) return hash;
  return `${hash.slice(0, 10)}…${hash.slice(-6)}`;
}

function verdictBadgeClass(verdict: string): string {
  switch (verdict.toUpperCase()) {
    case 'MATCH':
      return 'border-emerald-500/40 bg-emerald-500/15 text-[#10B981]';
    case 'HOLD':
    case 'UNMATCHED':
    case 'CONFLICT':
      return 'border-red-500/40 bg-red-500/15 text-[#EF4444]';
    default:
      return 'border-amber-500/40 bg-amber-500/15 text-[#F59E0B]';
  }
}

function statusBadgeClass(status: PendingApprovalItem['status']): string {
  switch (status) {
    case 'PENDING':
      return 'border-amber-500/50 bg-amber-500/15 text-[#F59E0B]';
    case 'APPROVED':
    case 'EDITED':
      return 'border-emerald-500/40 bg-emerald-500/15 text-[#10B981]';
    case 'REJECTED':
      return 'border-red-500/40 bg-red-500/15 text-[#EF4444]';
    default:
      return 'border-slate-700 bg-slate-800 text-slate-300';
  }
}

function actionBadgeClass(action: ApprovalResult['action_executed']): string {
  switch (action) {
    case 'NCR_ISSUED':
      return 'border-red-500/40 bg-red-500/15 text-[#EF4444]';
    case 'RFI_DRAFTED':
      return 'border-amber-500/40 bg-amber-500/15 text-[#F59E0B]';
    case 'CANCELLED':
      return 'border-slate-600 bg-slate-800 text-slate-300';
  }
}

export function ApprovalInbox({
  items,
  loading,
  onApprove,
  onRefresh,
}: ApprovalInboxProps) {
  const [notesByThread, setNotesByThread] = useState<Record<string, string>>({});
  const [submittingThreadId, setSubmittingThreadId] = useState<string | null>(null);
  const [activeDecision, setActiveDecision] = useState<'approve' | 'edit' | 'reject' | null>(
    null,
  );
  const [refreshing, setRefreshing] = useState(false);
  const [lastResult, setLastResult] = useState<ApprovalResult | null>(null);
  const [resultsByThread, setResultsByThread] = useState<Record<string, ApprovalResult>>({});
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedHash, setCopiedHash] = useState<string | null>(null);

  const pendingItems = items.filter((item) => item.status === 'PENDING');
  const decidedItems = items.filter((item) => item.status !== 'PENDING');

  async function handleRefresh() {
    setRefreshing(true);
    setErrorMsg(null);
    try {
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to refresh approvals.');
    } finally {
      setRefreshing(false);
    }
  }

  async function handleDecision(
    threadId: string,
    decision: 'approve' | 'edit' | 'reject',
  ) {
    setSubmittingThreadId(threadId);
    setActiveDecision(decision);
    setErrorMsg(null);
    try {
      const notes = notesByThread[threadId] ?? '';
      const result = await onApprove(threadId, decision, notes);
      if (result) {
        setLastResult(result);
        setResultsByThread((prev) => ({ ...prev, [threadId]: result }));
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to submit approval decision.');
    } finally {
      setSubmittingThreadId(null);
      setActiveDecision(null);
    }
  }

  async function handleCopyHash(hash: string) {
    try {
      await navigator.clipboard.writeText(hash);
      setCopiedHash(hash);
    } catch {
      // Clipboard API unavailable in restricted context
    }
  }

  function renderCheckpointCard(item: PendingApprovalItem) {
    const isPending = item.status === 'PENDING';
    const isBusy = submittingThreadId === item.thread_id || loading;
    const itemResult = resultsByThread[item.thread_id];
    const confidencePct = (item.confidence * 100).toFixed(1);
    const belowThreshold = item.confidence < 0.78;

    return (
      <article
        key={item.thread_id}
        className={`rounded-lg border p-4 transition-colors ${
          isPending
            ? 'border-amber-500/35 bg-[#0B0F17]'
            : 'border-slate-800 bg-[#0B0F17]/75 opacity-90'
        }`}
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wide ${statusBadgeClass(
                item.status,
              )}`}
            >
              {item.status}
            </span>
            <span
              className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wide ${verdictBadgeClass(
                item.verdict,
              )}`}
            >
              {item.verdict}
            </span>
            <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-300">
              {item.source_kind}
            </span>
            <span className="font-mono text-xs text-slate-300" title={item.thread_id}>
              {item.thread_id}
            </span>
          </div>

          <div className="font-mono text-xs text-slate-400 tabular-nums">
            {item.created_at}
          </div>
        </div>

        <div className="mt-3 grid grid-cols-2 gap-3 rounded-md border border-slate-800/80 bg-[#111827] p-3 sm:grid-cols-5">
          <div>
            <div className="text-[11px] uppercase tracking-wider text-slate-400">PO ID</div>
            <div className="mt-0.5 font-mono text-xs font-medium text-slate-100 tabular-nums">
              {item.po_id ?? '—'}
            </div>
          </div>
          <div>
            <div className="text-[11px] uppercase tracking-wider text-slate-400">Material</div>
            <div className="mt-0.5 font-mono text-xs font-medium text-slate-100 tabular-nums">
              {item.material_id ?? '—'}
            </div>
          </div>
          <div>
            <div className="text-[11px] uppercase tracking-wider text-slate-400">Confidence</div>
            <div
              className={`mt-0.5 font-mono text-xs font-semibold tabular-nums ${
                belowThreshold ? 'text-[#F59E0B]' : 'text-[#10B981]'
              }`}
            >
              {confidencePct}% ({item.confidence.toFixed(3)})
            </div>
          </div>
          <div>
            <div className="text-[11px] uppercase tracking-wider text-slate-400">
              Financial Exposure
            </div>
            <div
              className={`mt-0.5 font-mono text-xs font-semibold tabular-nums ${
                item.financial_exposure_usd > 0 ? 'text-[#EF4444]' : 'text-slate-200'
              }`}
            >
              {formatUsd(item.financial_exposure_usd)}
            </div>
          </div>
          <div>
            <div className="text-[11px] uppercase tracking-wider text-slate-400">
              Recommended Action
            </div>
            <div className="mt-0.5 font-mono text-xs font-semibold text-amber-300">
              {item.recommended_action}
            </div>
          </div>
        </div>

        <p className="mt-3 text-sm leading-relaxed text-slate-200">{item.summary}</p>

        {isPending ? (
          <div className="mt-4 space-y-3 border-t border-slate-800 pt-3">
            <div>
              <label
                htmlFor={`notes-${item.thread_id}`}
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Superintendent Review Notes / Draft Edit Instructions
              </label>
              <textarea
                id={`notes-${item.thread_id}`}
                rows={2}
                value={notesByThread[item.thread_id] ?? ''}
                onChange={(e) =>
                  setNotesByThread((prev) => ({
                    ...prev,
                    [item.thread_id]: e.target.value,
                  }))
                }
                disabled={isBusy}
                placeholder="Enter inspection findings, revision hold rationale, or NCR/RFI notes..."
                className="w-full rounded-md border border-slate-700 bg-[#111827] px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-[#F59E0B] focus:outline-none disabled:opacity-60"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleDecision(item.thread_id, 'approve')}
                className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/50 bg-[#10B981]/15 px-3 py-1.5 text-xs font-semibold text-[#10B981] transition hover:bg-[#10B981]/25 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {submittingThreadId === item.thread_id && activeDecision === 'approve'
                  ? 'Committing...'
                  : 'Approve Local NCR/RFI Draft'}
              </button>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleDecision(item.thread_id, 'edit')}
                className="inline-flex items-center gap-1.5 rounded-md border border-amber-500/50 bg-[#F59E0B]/15 px-3 py-1.5 text-xs font-semibold text-[#F59E0B] transition hover:bg-[#F59E0B]/25 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Edit3 className="h-3.5 w-3.5" />
                {submittingThreadId === item.thread_id && activeDecision === 'edit'
                  ? 'Committing...'
                  : 'Edit & Approve'}
              </button>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleDecision(item.thread_id, 'reject')}
                className="inline-flex items-center gap-1.5 rounded-md border border-red-500/50 bg-[#EF4444]/15 px-3 py-1.5 text-xs font-semibold text-[#EF4444] transition hover:bg-[#EF4444]/25 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <XCircle className="h-3.5 w-3.5" />
                {submittingThreadId === item.thread_id && activeDecision === 'reject'
                  ? 'Cancelling...'
                  : 'Reject / Cancel'}
              </button>
            </div>
          </div>
        ) : (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2.5 text-xs text-slate-400">
            <span className="font-mono">
              Checkpoint finalized ({item.status}) — LangGraph interrupt() resumed
            </span>
            {itemResult ? (
              <span className="font-mono text-emerald-400">
                {itemResult.action_executed} · {itemResult.draft_id}
              </span>
            ) : null}
          </div>
        )}
      </article>
    );
  }

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-[#111827] p-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-lg font-semibold text-slate-100">
              LangGraph Approval Inbox
            </h2>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#F59E0B]">
              <FileText className="h-3 w-3" />
              ADVISORY ONLY · LOCAL DRAFTS ONLY
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Paused <span className="font-mono text-slate-300">interrupt()</span> checkpoints
            require explicit human sign-off. No external emails are sent and baseline schedules
            remain immutable.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Server-derived trusted reviewer badge (never editable) */}
          <div
            className="inline-flex items-center gap-2 rounded-md border border-emerald-500/35 bg-[#0B0F17] px-3 py-1.5"
            title="Approver identity is resolved strictly server-side from SITELEDGER_APPROVER_ID and cannot be overridden by model or client inputs."
          >
            <Lock className="h-3.5 w-3.5 text-[#10B981]" />
            <div className="text-left">
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                Trusted Local Reviewer (Server-Derived)
              </div>
              <div className="font-mono text-xs font-semibold text-[#10B981]">
                SUPT-INDUS-01
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void handleRefresh()}
            disabled={loading || refreshing}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-[#0B0F17] px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-slate-500 hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing || loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Error alert */}
      {errorMsg ? (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-xs text-[#EF4444]"
        >
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={() => setErrorMsg(null)}
            className="text-slate-400 hover:text-slate-200"
            aria-label="Dismiss error"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      {/* Returned ApprovalResult Banner */}
      {lastResult ? (
        <div className="rounded-lg border border-emerald-500/40 bg-[#0B0F17] p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#10B981]" />
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                Checkpoint Committed
              </span>
              <span
                className={`rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${actionBadgeClass(
                  lastResult.action_executed,
                )}`}
              >
                {lastResult.action_executed}
              </span>
              <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-100">
                {lastResult.draft_id}
              </span>
              {lastResult.duplicate_prevented ? (
                <span className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-[#F59E0B]">
                  DUPLICATE PREVENTED (IDEMPOTENT)
                </span>
              ) : (
                <span className="rounded border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-[#10B981]">
                  NEW AUDIT ENTRY
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => setLastResult(null)}
              className="text-slate-400 hover:text-slate-200"
              aria-label="Dismiss approval result"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="mt-3 grid grid-cols-1 gap-2 font-mono text-xs sm:grid-cols-3">
            <div className="rounded border border-slate-800 bg-[#111827] px-2.5 py-1.5">
              <span className="text-slate-400">thread_id: </span>
              <span className="text-slate-100">{lastResult.thread_id}</span>
            </div>
            <div className="rounded border border-slate-800 bg-[#111827] px-2.5 py-1.5">
              <span className="text-slate-400">approver_id: </span>
              <span className="text-[#10B981]">{lastResult.approver_id}</span>
            </div>
            <div className="flex items-center justify-between gap-2 rounded border border-slate-800 bg-[#111827] px-2.5 py-1.5">
              <div className="truncate" title={lastResult.audit_hash_sha256}>
                <span className="text-slate-400">sha256: </span>
                <span className="text-slate-100">
                  {truncateHash(lastResult.audit_hash_sha256)}
                </span>
              </div>
              <button
                type="button"
                onClick={() => void handleCopyHash(lastResult.audit_hash_sha256)}
                className="shrink-0 text-slate-400 hover:text-slate-100"
                title="Copy full audit SHA-256 hash"
              >
                {copiedHash === lastResult.audit_hash_sha256 ? (
                  <Check className="h-3.5 w-3.5 text-[#10B981]" />
                ) : (
                  <Copy className="h-3.5 w-3.5" />
                )}
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {/* Summary Counts */}
      <div className="flex flex-wrap items-center gap-3 text-xs tabular-nums">
        <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 font-mono text-[#F59E0B]">
          Pending Gate: {pendingItems.length}
        </span>
        <span className="rounded border border-slate-700 bg-[#0B0F17] px-2.5 py-1 font-mono text-slate-300">
          Decided History: {decidedItems.length}
        </span>
      </div>

      {/* Empty State */}
      {items.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-800 bg-[#0B0F17] p-8 text-center">
          <p className="text-sm font-medium text-slate-300">
            No paused or decided approval checkpoints yet.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Run a Gate Photo or Site-Walk Audio verification that triggers{' '}
            <span className="font-mono text-slate-400">needs_human = true</span> to create a
            LangGraph <span className="font-mono text-slate-400">interrupt()</span> checkpoint.
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Pending Checkpoints First */}
          <div className="space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#F59E0B] tabular-nums">
              Pending Human Gate ({pendingItems.length})
            </h3>
            {pendingItems.length === 0 ? (
              <div className="rounded-lg border border-slate-800 bg-[#0B0F17] px-4 py-3 text-xs text-slate-400">
                All checkpoints have been resolved.
              </div>
            ) : (
              <div className="space-y-3">{pendingItems.map(renderCheckpointCard)}</div>
            )}
          </div>

          {/* Decided Checkpoints Clearly Labeled Below */}
          {decidedItems.length > 0 ? (
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 tabular-nums">
                Decided Checkpoints ({decidedItems.length})
              </h3>
              <div className="space-y-3">{decidedItems.map(renderCheckpointCard)}</div>
            </div>
          ) : null}
        </div>
      )}
    </section>
  );
}
