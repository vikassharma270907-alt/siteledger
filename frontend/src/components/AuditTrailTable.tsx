import { useState } from 'react';
import {
  Check,
  Copy,
  Download,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import type { AuditLogEntry, AuditTrailResponse } from '../api';

export interface AuditTrailTableProps {
  auditTrail: AuditTrailResponse | null;
  onRefresh: () => Promise<void>;
}

function truncateHash(hash: string): string {
  if (hash === 'GENESIS' || hash.length <= 14) return hash;
  return `${hash.slice(0, 8)}…${hash.slice(-6)}`;
}

function actionBadgeClass(action: string): string {
  switch (action) {
    case 'NCR_ISSUED':
      return 'border-red-500/40 bg-red-500/15 text-[#EF4444]';
    case 'RFI_DRAFTED':
      return 'border-amber-500/40 bg-amber-500/15 text-[#F59E0B]';
    case 'CANCELLED':
      return 'border-slate-600 bg-slate-800 text-slate-300';
    default:
      return 'border-emerald-500/40 bg-emerald-500/15 text-[#10B981]';
  }
}

function escapeCsvCell(value: unknown): string {
  const str = String(value ?? '');
  if (str.includes(',') || str.includes('"') || str.includes('\n') || str.includes('\r')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function entriesToCsv(entries: AuditLogEntry[]): string {
  const headers = [
    'seq',
    'created_at',
    'thread_id',
    'idempotency_key',
    'approver_id',
    'decision',
    'action_executed',
    'draft_id',
    'payload_hash',
    'prev_hash',
    'entry_hash',
    'notes',
  ];
  const rows = entries.map((e) =>
    [
      e.seq,
      e.created_at,
      e.thread_id,
      e.idempotency_key,
      e.approver_id,
      e.decision,
      e.action_executed,
      e.draft_id,
      e.payload_hash,
      e.prev_hash,
      e.entry_hash,
      e.notes,
    ]
      .map(escapeCsvCell)
      .join(','),
  );
  return [headers.join(','), ...rows].join('\r\n');
}

export function AuditTrailTable({ auditTrail, onRefresh }: AuditTrailTableProps) {
  const [refreshing, setRefreshing] = useState(false);
  const [copiedSeq, setCopiedSeq] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const entries = auditTrail?.entries ?? [];
  const entryCount = auditTrail?.entry_count ?? 0;
  const isVerified = auditTrail?.chain_verified === true;
  const hasEntries = entries.length > 0;

  async function handleRefresh() {
    setRefreshing(true);
    setErrorMsg(null);
    try {
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to refresh audit trail.');
    } finally {
      setRefreshing(false);
    }
  }

  function handleExportJson() {
    if (!auditTrail) return;
    const payload = {
      schema_version: auditTrail.schema_version,
      synthetic: auditTrail.synthetic,
      chain_verified: auditTrail.chain_verified,
      entry_count: auditTrail.entry_count,
      entries: auditTrail.entries,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: 'application/json;charset=utf-8',
    });
    triggerDownload(blob, 'siteledger-audit-trail.json');
  }

  function handleExportCsv() {
    if (!auditTrail) return;
    const csv = entriesToCsv(auditTrail.entries);
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    triggerDownload(blob, 'siteledger-audit-trail.csv');
  }

  async function handleCopyChain(entry: AuditLogEntry) {
    try {
      await navigator.clipboard.writeText(`${entry.prev_hash} -> ${entry.entry_hash}`);
      setCopiedSeq(entry.seq);
    } catch {
      // Clipboard API unavailable in restricted context
    }
  }

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-[#111827] p-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-lg font-semibold text-slate-100">
              Immutable SHA-256 Audit Ledger
            </h2>

            {isVerified ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#10B981]">
                <ShieldCheck className="h-3.5 w-3.5" />
                CHAIN VERIFIED
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-red-500/40 bg-red-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#EF4444]">
                <ShieldAlert className="h-3.5 w-3.5" />
                CHAIN BROKEN
              </span>
            )}

            <span className="rounded border border-slate-700 bg-[#0B0F17] px-2.5 py-0.5 font-mono text-[11px] text-slate-200 tabular-nums">
              {entryCount} {entryCount === 1 ? 'entry' : 'entries'}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            SQLite WAL append-only audit log with <span className="font-mono">INSERT OR IGNORE</span>{' '}
            idempotency and cryptographic <span className="font-mono">prev_hash → entry_hash</span>{' '}
            linking.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleRefresh()}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-[#0B0F17] px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-500 hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh
          </button>

          <button
            type="button"
            onClick={handleExportJson}
            disabled={!hasEntries}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-[#0B0F17] px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-[#F59E0B]/60 hover:text-[#F59E0B] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Download className="h-3.5 w-3.5" />
            Export JSON
          </button>

          <button
            type="button"
            onClick={handleExportCsv}
            disabled={!hasEntries}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-[#0B0F17] px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-[#10B981]/60 hover:text-[#10B981] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
        </div>
      </div>

      {errorMsg ? (
        <div
          role="alert"
          className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-[#EF4444]"
        >
          {errorMsg}
        </div>
      ) : null}

      {/* Table */}
      {auditTrail === null ? (
        <div className="rounded-lg border border-slate-800 bg-[#0B0F17] p-8 text-center text-xs text-slate-400">
          Loading audit ledger from backend...
        </div>
      ) : entries.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-800 bg-[#0B0F17] p-8 text-center">
          <p className="text-sm font-medium text-slate-300">No audit entries recorded yet.</p>
          <p className="mt-1 text-xs text-slate-500">
            Approve, edit, or reject a checkpoint in the Approval Inbox to append the first
            hash-chained record.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-800 bg-[#0B0F17]">
          <table className="w-full border-collapse text-left font-mono text-xs tabular-nums">
            <thead>
              <tr className="border-b border-slate-800 bg-[#111827]/90 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="px-3 py-2.5">seq</th>
                <th className="px-3 py-2.5">created_at</th>
                <th className="px-3 py-2.5">thread_id</th>
                <th className="px-3 py-2.5">idempotency_key</th>
                <th className="px-3 py-2.5">approver_id</th>
                <th className="px-3 py-2.5">action_executed</th>
                <th className="px-3 py-2.5">draft_id</th>
                <th className="px-3 py-2.5">prev_hash -&gt; entry_hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {entries.map((entry) => {
                const fullChain = `${entry.prev_hash} -> ${entry.entry_hash}`;
                const isCopied = copiedSeq === entry.seq;

                return (
                  <tr
                    key={entry.seq}
                    className="transition-colors hover:bg-[#111827]/60"
                  >
                    <td className="whitespace-nowrap px-3 py-2.5 font-semibold text-slate-200">
                      #{entry.seq}
                    </td>
                    <td
                      className="whitespace-nowrap px-3 py-2.5 text-slate-400"
                      title={entry.created_at}
                    >
                      {entry.created_at}
                    </td>
                    <td
                      className="max-w-[160px] truncate px-3 py-2.5 text-slate-200"
                      title={entry.thread_id}
                    >
                      {entry.thread_id}
                    </td>
                    <td
                      className="max-w-[190px] truncate px-3 py-2.5 text-slate-300"
                      title={entry.idempotency_key}
                    >
                      {entry.idempotency_key}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-[#10B981]">
                      {entry.approver_id}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5">
                      <span
                        className={`inline-flex rounded border px-2 py-0.5 text-[11px] font-semibold ${actionBadgeClass(
                          entry.action_executed,
                        )}`}
                      >
                        {entry.action_executed}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 font-semibold text-slate-100">
                      {entry.draft_id}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5">
                      <div className="flex items-center gap-2">
                        <span
                          className="text-slate-300"
                          title={fullChain}
                        >
                          <span className="text-slate-500">
                            {truncateHash(entry.prev_hash)}
                          </span>
                          <span className="mx-1 text-amber-400">-&gt;</span>
                          <span className="text-emerald-300">
                            {truncateHash(entry.entry_hash)}
                          </span>
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleCopyChain(entry)}
                          title={`Copy full hash chain: ${fullChain}`}
                          aria-label={`Copy hash chain for entry ${entry.seq}`}
                          className="rounded p-1 text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
                        >
                          {isCopied ? (
                            <Check className="h-3.5 w-3.5 text-[#10B981]" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" />
                          )}
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
