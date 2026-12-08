import { AlertTriangle } from 'lucide-react';

export interface FallbackNoticeProps {
  reason: string;
}

/** States why hybrid extraction did not run, so an offline result is never mistaken for a model result. */
export function FallbackNotice({ reason }: FallbackNoticeProps) {
  return (
    <p
      role="status"
      className="mt-3 flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 font-mono text-xs text-amber-200"
    >
      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>
        Hybrid extraction did not run; this result uses offline extraction only. Reason: {reason}
      </span>
    </p>
  );
}
