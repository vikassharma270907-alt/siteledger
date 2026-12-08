// VITE_API_SAME_ORIGIN=true builds the bundle that FastAPI serves itself (backend/web, used on
// Render), so the page calls /api/* on the host that served it. Otherwise use VITE_API_BASE_URL
// (for example on Vercel) or the local dev API.
export const API_BASE_URL: string =
  import.meta.env.VITE_API_SAME_ORIGIN === 'true'
    ? ''
    : import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export interface HealthStatus {
  status: string;
  schema_version: string;
  synthetic: boolean;
  yunet_available: boolean;
  rapidocr_available: boolean;
  gemini_key_present: boolean;
  baseline_handover_day: number;
}

export interface Citation {
  kind: string;
  document: string;
  page: number | null;
  line: number | null;
  quote: string;
  bbox: number[] | null;
  audio_timestamp: string | null;
}

export type FieldDiffSeverity =
  | 'MATCH'
  | 'HOLD'
  | 'REVIEW'
  | 'UNMATCHED'
  | 'CONFLICT'
  | 'INFO';

export interface FieldDiff {
  field: string;
  expected: string | null;
  observed: string | null;
  severity: FieldDiffSeverity;
}

export interface ActivityBar {
  activity_id: string;
  name: string;
  dur: number;
  preds: string[];
  mat: string | null;
  base_es: number;
  base_ef: number;
  base_ls: number;
  base_lf: number;
  base_tf: number;
  new_es: number;
  new_ef: number;
  new_ls: number;
  new_lf: number;
  new_tf: number;
  slip_days: number;
  is_critical: boolean;
  is_baseline_critical: boolean;
}

export interface RecoveryOption {
  material_id: string;
  action: string;
  recover_days: number;
  recovery_cost_usd: number;
  avoided_exposure_usd: number;
  net_savings_usd: number;
  resulting_handover_day: number;
  unrecovered_days: number;
}

export interface CascadeResult {
  schema_version: string;
  synthetic: boolean;
  material_id: string | null;
  extra_delay_days: number;
  baseline_handover_day: number;
  new_handover_day: number;
  net_slip_days: number;
  financial_exposure_usd: number;
  assumption_source: string;
  slipped_activities: Record<string, number>;
  new_critical_path: string[];
  best_recovery_summary: string;
  recovery_cost_usd: number;
  net_savings_usd: number;
  unrecovered_days: number;
  activity_bars: ActivityBar[];
  recovery_options: RecoveryOption[];
}

export type VerificationVerdict =
  | 'MATCH'
  | 'HOLD'
  | 'REVIEW'
  | 'UNMATCHED'
  | 'CONFLICT';

export interface DeliveryVerificationResult {
  schema_version: string;
  synthetic: boolean;
  project_id: string;
  observation_id: string;
  verdict: VerificationVerdict;
  po_id: string | null;
  material_id: string | null;
  field_diffs: FieldDiff[];
  citations: Citation[];
  confidence: number;
  confidence_reasons: string[];
  faces_redacted: number;
  privacy_blocked: boolean;
  shockwatch_triggered: boolean;
  mode_used: string;
  /** Set only when hybrid mode was requested and the model call did not run. */
  fallback_reason: string | null;
  latency_ms: number;
  estimated_cost_usd: number;
  needs_human: boolean;
  thread_id: string;
  redacted_image_id: string | null;
  recommended_action: string | null;
  cascade: CascadeResult | null;
}

export interface SiteWalkDecision {
  quote: string;
  start_sec: number;
  end_sec: number;
  target_po: string | null;
  material_id: string | null;
  conflict_type: string;
  estimated_delay_days: number;
}

export interface SiteWalkResult {
  schema_version: string;
  synthetic: boolean;
  project_id: string;
  decisions: SiteWalkDecision[];
  citations: Citation[];
  confidence: number;
  needs_human: boolean;
  thread_id: string;
  cascades: CascadeResult[];
  mode_used: string;
  /** Set only when hybrid mode was requested and the model call did not run. */
  fallback_reason: string | null;
  latency_ms: number;
  estimated_cost_usd: number;
}

export interface RiskRadarItem {
  material_id: string;
  material_name: string;
  po_id: string;
  csi_section: string;
  activity_id: string;
  eta_day: number;
  roj_day: number;
  breaking_point_days: number;
  confidence: number;
  risk_score: number;
  silent_killer_flag: boolean;
}

export interface RiskRadarResponse {
  schema_version: string;
  synthetic: boolean;
  project_id: string;
  baseline_handover_day: number;
  items: RiskRadarItem[];
}

export interface PendingApprovalItem {
  thread_id: string;
  created_at: string;
  project_id: string;
  po_id: string | null;
  material_id: string | null;
  verdict: string;
  confidence: number;
  financial_exposure_usd: number;
  recommended_action: string;
  status: 'PENDING' | 'APPROVED' | 'EDITED' | 'REJECTED';
  summary: string;
  source_kind: string;
}

export interface ApprovalResult {
  schema_version: string;
  synthetic: boolean;
  thread_id: string;
  idempotency_key: string;
  action_executed: 'NCR_ISSUED' | 'RFI_DRAFTED' | 'CANCELLED';
  draft_id: string;
  audit_hash_sha256: string;
  prev_hash_sha256: string;
  duplicate_prevented: boolean;
  approver_id: string;
  notes: string;
  draft_payload: Record<string, unknown>;
}

export interface AuditLogEntry {
  seq: number;
  created_at: string;
  thread_id: string;
  idempotency_key: string;
  approver_id: string;
  decision: string;
  action_executed: string;
  draft_id: string;
  payload_hash: string;
  prev_hash: string;
  entry_hash: string;
  notes: string;
  draft_payload: Record<string, unknown>;
}

export interface AuditTrailResponse {
  schema_version: string;
  synthetic: boolean;
  chain_verified: boolean;
  entry_count: number;
  entries: AuditLogEntry[];
}

export interface PdfQuarantineFinding {
  page: number;
  reason: string;
  snippet: string;
  font_size: number | null;
  color_hex: string | null;
}

export interface PdfInspectResult {
  schema_version: string;
  synthetic: boolean;
  document: string;
  total_pages: number;
  clean_lines_count: number;
  clean_preview: string[];
  quarantined_count: number;
  quarantined_findings: PdfQuarantineFinding[];
  injection_detected: boolean;
}

export interface FixtureSummary {
  fixture_id: string;
  kind: 'photo' | 'audio' | 'pdf';
  title: string;
  description: string;
  default_bay: string;
  material_id: string | null;
  expected_verdict: string | null;
  media_id: string;
}

export interface BaselineMaterial {
  po_id: string;
  csi_section: string;
  csi_title: string;
  part_tag: string;
  approved_revision: string;
  expected_qty: number;
  receiving_bay: string;
  eta: number;
  confidence: number;
  expedite_cost_per_day: number;
  max_recover_days: number;
  submittal_doc: string;
  vendor_code: string;
}

export interface BaselineResponse {
  schema_version: string;
  synthetic: boolean;
  project_id: string;
  project_name: string;
  activities: ActivityBar[];
  materials: Record<string, BaselineMaterial>;
  critical_path: string[];
  baseline_handover_day: number;
  daily_delay_cost_usd: number;
  assumption_source: string;
  risk_radar: RiskRadarItem[];
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const isGet = !init?.method || init.method.toUpperCase() === 'GET';
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch (err) {
    if (isGet && err instanceof TypeError) {
      // Single 350ms backoff retry on GET network TypeError for cold backend startup
      await new Promise<void>((resolve) => {
        globalThis.setTimeout(resolve, 350);
      });
      res = await fetch(url, init);
    } else {
      throw err;
    }
  }
  if (!res.ok) {
    let detail = `HTTP ${res.status} ${res.statusText}`;
    try {
      const errBody = (await res.json()) as { detail?: string };
      if (errBody && typeof errBody.detail === 'string' && errBody.detail.length > 0) {
        detail = errBody.detail;
      }
    } catch {
      // keep default HTTP status message
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export function fetchHealth(): Promise<HealthStatus> {
  return requestJson<HealthStatus>('/api/health');
}

export function fetchBaseline(projectId = 'indus_dc1'): Promise<BaselineResponse> {
  const params = new URLSearchParams({ project_id: projectId });
  return requestJson<BaselineResponse>(`/api/baseline?${params.toString()}`);
}

export async function fetchFixtures(): Promise<FixtureSummary[]> {
  const data = await requestJson<{ items: FixtureSummary[] }>('/api/fixtures');
  return data.items;
}

export function verifyPhoto(params: {
  fixtureId?: string;
  file?: File;
  receivingBay: string;
  mode: 'hybrid' | 'offline';
  projectId?: string;
}): Promise<DeliveryVerificationResult> {
  if (params.file) {
    const formData = new FormData();
    formData.append('file', params.file);
    formData.append('receiving_bay', params.receivingBay);
    formData.append('mode', params.mode);
    if (params.fixtureId) {
      formData.append('fixture_id', params.fixtureId);
    }
    if (params.projectId) {
      formData.append('project_id', params.projectId);
    }
    return requestJson<DeliveryVerificationResult>('/api/verify-photo', {
      method: 'POST',
      body: formData,
    });
  }

  return requestJson<DeliveryVerificationResult>('/api/verify-photo', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      fixture_id: params.fixtureId,
      receiving_bay: params.receivingBay,
      mode: params.mode,
      ...(params.projectId ? { project_id: params.projectId } : {}),
    }),
  });
}

export function verifyAudio(params: {
  fixtureId?: string;
  file?: File;
  zoneId?: string;
  speakerRole?: string;
  mode: 'hybrid' | 'offline';
  projectId?: string;
}): Promise<SiteWalkResult> {
  if (params.file) {
    const formData = new FormData();
    formData.append('file', params.file);
    formData.append('zone_id', params.zoneId ?? 'Zone-GenYard');
    formData.append('synthetic_speaker_role', params.speakerRole ?? 'ROLE-SUPT-01');
    formData.append('mode', params.mode);
    if (params.fixtureId) {
      formData.append('fixture_id', params.fixtureId);
    }
    if (params.projectId) {
      formData.append('project_id', params.projectId);
    }
    return requestJson<SiteWalkResult>('/api/verify-audio', {
      method: 'POST',
      body: formData,
    });
  }

  return requestJson<SiteWalkResult>('/api/verify-audio', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      fixture_id: params.fixtureId,
      zone_id: params.zoneId ?? 'Zone-GenYard',
      synthetic_speaker_role: params.speakerRole ?? 'ROLE-SUPT-01',
      mode: params.mode,
      ...(params.projectId ? { project_id: params.projectId } : {}),
    }),
  });
}

export function simulateCascade(params: {
  projectId?: string;
  materialId: string;
  extraDelayDays: number;
  dailyDelayCostUsd?: number;
}): Promise<CascadeResult> {
  return requestJson<CascadeResult>('/api/simulate-cascade', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      project_id: params.projectId ?? 'indus_dc1',
      material_id: params.materialId,
      extra_delay_days: params.extraDelayDays,
      daily_delay_cost_usd: params.dailyDelayCostUsd ?? 180000.0,
    }),
  });
}

export function fetchRiskRadar(
  projectId = 'indus_dc1',
  topK = 8,
): Promise<RiskRadarResponse> {
  const params = new URLSearchParams({
    project_id: projectId,
    top_k: String(topK),
  });
  return requestJson<RiskRadarResponse>(`/api/risk-radar?${params.toString()}`);
}

export async function fetchApprovals(): Promise<PendingApprovalItem[]> {
  const data = await requestJson<{ items: PendingApprovalItem[] }>('/api/approvals');
  return data.items;
}

export function submitApproval(params: {
  threadId: string;
  decision: 'approve' | 'edit' | 'reject';
  notes: string;
}): Promise<ApprovalResult> {
  return requestJson<ApprovalResult>('/api/approve', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      thread_id: params.threadId,
      decision: params.decision,
      notes: params.notes,
    }),
  });
}

export function fetchAuditTrail(): Promise<AuditTrailResponse> {
  return requestJson<AuditTrailResponse>('/api/audit-trail');
}

export function inspectPdf(params: {
  fixtureId?: string;
  file?: File;
}): Promise<PdfInspectResult> {
  if (params.file) {
    const formData = new FormData();
    formData.append('file', params.file);
    if (params.fixtureId) {
      formData.append('fixture_id', params.fixtureId);
    }
    return requestJson<PdfInspectResult>('/api/inspect-pdf', {
      method: 'POST',
      body: formData,
    });
  }

  return requestJson<PdfInspectResult>('/api/inspect-pdf', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      fixture_id: params.fixtureId,
    }),
  });
}

export function getMediaUrl(mediaId: string): string {
  return `${API_BASE_URL}/api/media/${encodeURIComponent(mediaId)}`;
}
