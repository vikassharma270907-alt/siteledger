import { Suspense, lazy, useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertOctagon,
  CalendarRange,
  Camera,
  CheckSquare,
  FileSearch,
  History,
  Mic,
  Radar,
  RefreshCw,
  ShieldAlert,
  Wifi,
  WifiOff,
} from 'lucide-react';
import {
  fetchApprovals,
  fetchAuditTrail,
  fetchBaseline,
  fetchFixtures,
  fetchHealth,
  fetchRiskRadar,
  simulateCascade,
  submitApproval,
  verifyAudio,
  verifyPhoto,
} from './api';
import type {
  ApprovalResult,
  AuditTrailResponse,
  BaselineResponse,
  CascadeResult,
  DeliveryVerificationResult,
  FixtureSummary,
  HealthStatus,
  PendingApprovalItem,
  RiskRadarItem,
  SiteWalkResult,
} from './api';
import { GateVerifier } from './components/GateVerifier';

// Non-default tabs and the PDF modal load on demand; RiskRadarPanel pulls in recharts.
const AudioWalkVerifier = lazy(() =>
  import('./components/AudioWalkVerifier').then((m) => ({ default: m.AudioWalkVerifier })),
);
const CascadeGantt = lazy(() =>
  import('./components/CascadeGantt').then((m) => ({ default: m.CascadeGantt })),
);
const RiskRadarPanel = lazy(() =>
  import('./components/RiskRadarPanel').then((m) => ({ default: m.RiskRadarPanel })),
);
const ApprovalInbox = lazy(() =>
  import('./components/ApprovalInbox').then((m) => ({ default: m.ApprovalInbox })),
);
const AuditTrailTable = lazy(() =>
  import('./components/AuditTrailTable').then((m) => ({ default: m.AuditTrailTable })),
);
const PdfGuardModal = lazy(() =>
  import('./components/PdfGuardModal').then((m) => ({ default: m.PdfGuardModal })),
);

function TabFallback() {
  return (
    <div role="status" className="py-12 text-center font-mono text-xs text-slate-400">
      Loading panel…
    </div>
  );
}

type TabKey = 'gate' | 'audio' | 'cascade' | 'radar' | 'approvals' | 'audit';

interface DemoScenario {
  id: string;
  label: string;
  run: () => Promise<void>;
}

export function App() {
  const [activeTab, setActiveTab] = useState<TabKey>('gate');
  const [mode, setMode] = useState<'hybrid' | 'offline'>('offline');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [pdfModalOpen, setPdfModalOpen] = useState<boolean>(false);
  // Mount the lazy modal on first open, then keep it mounted, matching the pre-split behavior
  // (it re-inspects SPEC-POISON on every open and shows the previous result until that returns).
  const [pdfModalMounted, setPdfModalMounted] = useState<boolean>(false);

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [baseline, setBaseline] = useState<BaselineResponse | null>(null);
  const [fixtures, setFixtures] = useState<FixtureSummary[]>([]);
  const [riskRadarItems, setRiskRadarItems] = useState<RiskRadarItem[]>([]);
  const [approvals, setApprovals] = useState<PendingApprovalItem[]>([]);
  const [auditTrail, setAuditTrail] = useState<AuditTrailResponse | null>(null);

  const [photoResult, setPhotoResult] =
    useState<DeliveryVerificationResult | null>(null);
  const [audioResult, setAudioResult] = useState<SiteWalkResult | null>(null);
  const [cascadeResult, setCascadeResult] = useState<CascadeResult | null>(null);

  const refreshGovernance = useCallback(async () => {
    const [nextApprovals, nextAudit] = await Promise.all([
      fetchApprovals(),
      fetchAuditTrail(),
    ]);
    setApprovals(nextApprovals);
    setAuditTrail(nextAudit);
  }, []);

  const fetchInitialData = useCallback(async () => {
    const [h, b, f, rr, ap, au] = await Promise.all([
      fetchHealth(),
      fetchBaseline('indus_dc1'),
      fetchFixtures(),
      fetchRiskRadar('indus_dc1', 8),
      fetchApprovals(),
      fetchAuditTrail(),
    ]);
    return { h, b, f, rr, ap, au };
  }, []);

  const loadInitial = useCallback(async () => {
    setError(null);
    try {
      const { h, b, f, rr, ap, au } = await fetchInitialData();
      setHealth(h);
      setBaseline(b);
      setFixtures(f);
      setRiskRadarItems(rr.items);
      setApprovals(ap);
      setAuditTrail(au);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Failed to connect to SiteLedger FastAPI backend.',
      );
    }
  }, [fetchInitialData]);

  useEffect(() => {
    let active = true;
    fetchInitialData()
      .then(({ h, b, f, rr, ap, au }) => {
        if (!active) return;
        setHealth(h);
        setBaseline(b);
        setFixtures(f);
        setRiskRadarItems(rr.items);
        setApprovals(ap);
        setAuditTrail(au);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error
            ? err.message
            : 'Failed to connect to SiteLedger FastAPI backend.',
        );
      });
    return () => {
      active = false;
    };
  }, [fetchInitialData]);

  const handleVerifyPhoto = useCallback(
    async (params: {
      fixtureId?: string;
      file?: File;
      receivingBay: string;
      projectId?: string;
    }) => {
      setLoading(true);
      setError(null);
      try {
        const res = await verifyPhoto({ ...params, mode });
        setPhotoResult(res);
        if (res.cascade) {
          setCascadeResult(res.cascade);
        }
        await refreshGovernance();
      } catch (err) {
        setError(
          err instanceof Error ? err.message : 'Photo verification failed.',
        );
      } finally {
        setLoading(false);
      }
    },
    [mode, refreshGovernance],
  );

  const handleVerifyAudio = useCallback(
    async (params: {
      fixtureId?: string;
      file?: File;
      zoneId: string;
      speakerRole: string;
    }) => {
      setLoading(true);
      setError(null);
      try {
        const res = await verifyAudio({ ...params, mode });
        setAudioResult(res);
        if (res.cascades.length > 0) {
          setCascadeResult(res.cascades[0]);
        }
        await refreshGovernance();
      } catch (err) {
        setError(
          err instanceof Error ? err.message : 'Audio verification failed.',
        );
      } finally {
        setLoading(false);
      }
    },
    [mode, refreshGovernance],
  );

  const handleSimulateCascade = useCallback(
    async (materialId: string, extraDelayDays: number) => {
      setLoading(true);
      setError(null);
      try {
        const res = await simulateCascade({
          projectId: 'indus_dc1',
          materialId,
          extraDelayDays,
          dailyDelayCostUsd: baseline?.daily_delay_cost_usd,
        });
        setCascadeResult(res);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : 'Cascade simulation failed.',
        );
      } finally {
        setLoading(false);
      }
    },
    [baseline],
  );

  const handleJumpToCascade = useCallback((cascade: CascadeResult) => {
    setCascadeResult(cascade);
    setActiveTab('cascade');
  }, []);

  const handleSelectMaterialFromRadar = useCallback(
    (materialId: string) => {
      const target = riskRadarItems.find((r) => r.material_id === materialId);
      const delayDays = target ? target.breaking_point_days : 1;
      setActiveTab('cascade');
      void handleSimulateCascade(materialId, delayDays);
    },
    [handleSimulateCascade, riskRadarItems],
  );

  const handleApprove = useCallback(
    async (
      threadId: string,
      decision: 'approve' | 'edit' | 'reject',
      notes: string,
    ): Promise<ApprovalResult | null> => {
      setLoading(true);
      setError(null);
      try {
        const result = await submitApproval({ threadId, decision, notes });
        await refreshGovernance();
        return result;
      } catch (err) {
        setError(
          err instanceof Error ? err.message : 'Approval submission failed.',
        );
        return null;
      } finally {
        setLoading(false);
      }
    },
    [refreshGovernance],
  );

  const pendingApprovalsCount = useMemo(
    () => approvals.filter((item) => item.status === 'PENDING').length,
    [approvals],
  );

  const baselineDay =
    baseline?.baseline_handover_day ?? health?.baseline_handover_day ?? null;

  const scenarios: DemoScenario[] = useMemo(
    () => [
      {
        id: 's1',
        label: 'S1: SG-2B Rev B',
        run: async () => {
          setActiveTab('gate');
          await handleVerifyPhoto({
            fixtureId: 'FIX-02',
            receivingBay: 'Bay A',
          });
        },
      },
      {
        id: 's2',
        label: 'S2: Busway Short-Ship',
        run: async () => {
          setActiveTab('gate');
          await handleVerifyPhoto({
            fixtureId: 'FIX-03',
            receivingBay: 'Bay B',
          });
        },
      },
      {
        id: 's3',
        label: 'S3: Gen-Set Audio',
        run: async () => {
          setActiveTab('audio');
          await handleVerifyAudio({
            fixtureId: 'FIX-09',
            zoneId: 'Zone-GenYard',
            speakerRole: 'ROLE-SUPT-01',
          });
        },
      },
      {
        id: 's4',
        label: 'S4: CDU Float Contrast',
        run: async () => {
          setActiveTab('cascade');
          await handleSimulateCascade('MAT-CDU', 12);
        },
      },
      {
        id: 'shockwatch',
        label: 'ShockWatch Red',
        run: async () => {
          setActiveTab('gate');
          await handleVerifyPhoto({
            fixtureId: 'FIX-10',
            receivingBay: 'Bay A',
          });
        },
      },
      {
        id: 'conflict',
        label: 'Conflicting Qty',
        run: async () => {
          setActiveTab('gate');
          await handleVerifyPhoto({
            fixtureId: 'FIX-04',
            receivingBay: 'Bay A',
          });
        },
      },
      {
        id: 'unknown',
        label: 'Unknown Vendor',
        run: async () => {
          setActiveTab('gate');
          await handleVerifyPhoto({
            fixtureId: 'FIX-06',
            receivingBay: 'Bay A',
          });
        },
      },
      {
        id: 'holdout',
        label: 'Holdout CH-01',
        run: async () => {
          setActiveTab('gate');
          await handleVerifyPhoto({
            fixtureId: 'FIX-08',
            receivingBay: 'Bay D',
            projectId: 'holdout_chiller_ch01',
          });
        },
      },
    ],
    [handleSimulateCascade, handleVerifyAudio, handleVerifyPhoto],
  );

  const tabs: Array<{
    key: TabKey;
    label: string;
    icon: typeof Camera;
    badge?: number;
  }> = [
    { key: 'gate', label: 'Gate Verifier', icon: Camera },
    { key: 'audio', label: 'Site-Walk Audio', icon: Mic },
    { key: 'cascade', label: 'Cascade Gantt', icon: CalendarRange },
    { key: 'radar', label: 'Risk Radar', icon: Radar },
    {
      key: 'approvals',
      label: 'Approval Inbox',
      icon: CheckSquare,
      badge: pendingApprovalsCount,
    },
    { key: 'audit', label: 'Audit Trail', icon: History },
  ];

  return (
    <div className="min-h-screen bg-[#0B0F17] text-slate-100">
      {/* Top Command Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-[#0B0F17]/95 backdrop-blur-sm">
        <div className="mx-auto max-w-[1440px] px-4 py-3 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            {/* Brand + Baseline Pill + Advisory Pill */}
            <div className="flex flex-wrap items-center gap-2.5">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-md border border-amber-500/40 bg-amber-500/15 font-mono text-sm font-bold text-amber-400">
                  SL
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h1 className="text-base font-bold tracking-tight text-slate-100">
                      SiteLedger
                    </h1>
                    <span className="rounded border border-slate-700 bg-[#111827] px-2 py-0.5 font-mono text-[11px] text-slate-300 tabular-nums">
                      {baseline?.project_id ?? 'indus_dc1'} · Baseline Day{' '}
                      {baselineDay !== null ? baselineDay : '—'}
                    </span>
                  </div>
                </div>
              </div>

              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/15 px-3 py-1 font-mono text-[11px] font-semibold tracking-wider text-amber-300">
                <ShieldAlert className="h-3.5 w-3.5" />
                SYNTHETIC DEMO DATA · ADVISORY ONLY
              </span>
            </div>

            {/* Mode Toggle + PDF Guard + Refresh */}
            <div className="flex flex-wrap items-center gap-2">
              <div
                role="group"
                aria-label="Extraction Mode"
                className="inline-flex rounded-md border border-slate-700 bg-[#111827] p-0.5 font-mono text-xs"
              >
                <button
                  type="button"
                  onClick={() => setMode('offline')}
                  className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 transition ${
                    mode === 'offline'
                      ? 'bg-emerald-500/20 font-semibold text-emerald-300'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <WifiOff className="h-3.5 w-3.5" />
                  Offline ($0)
                </button>
                <button
                  type="button"
                  onClick={() => setMode('hybrid')}
                  className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 transition ${
                    mode === 'hybrid'
                      ? 'bg-amber-500/20 font-semibold text-amber-300'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <Wifi className="h-3.5 w-3.5" />
                  Online Hybrid
                  {health && !health.gemini_key_present && (
                    <span className="text-[10px] text-slate-400">
                      (fallback)
                    </span>
                  )}
                </button>
              </div>

              <button
                type="button"
                onClick={() => {
                  setPdfModalMounted(true);
                  setPdfModalOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 font-mono text-xs font-semibold text-amber-300 transition hover:bg-amber-500/20"
              >
                <FileSearch className="h-3.5 w-3.5" />
                PDF Security Guard
              </button>

              <button
                type="button"
                onClick={() => void loadInitial()}
                title="Reload baseline, fixtures, approvals, and audit trail"
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-[#111827] px-2.5 py-1.5 font-mono text-xs text-slate-300 transition hover:border-slate-600 hover:text-white"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`}
                />
                Sync
              </button>
            </div>
          </div>

          {/* 1-Click Demo Scenarios Strip */}
          <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-800/80 pt-2.5">
            <span className="mr-1 inline-flex items-center gap-1 font-mono text-[11px] uppercase tracking-wider text-slate-400">
              <Activity className="h-3 w-3 text-amber-400" />
              Demo Scenarios:
            </span>
            {scenarios.map((sc) => (
              <button
                key={sc.id}
                type="button"
                disabled={loading}
                onClick={() => void sc.run()}
                className="rounded border border-slate-700/90 bg-[#111827] px-2.5 py-1 font-mono text-[11px] text-slate-200 transition hover:border-amber-500/60 hover:bg-amber-500/10 hover:text-amber-300 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {sc.label}
              </button>
            ))}
          </div>

          {/* 6-Tab Navigation */}
          <nav
            aria-label="Primary sections"
            className="mt-3 flex flex-wrap gap-1 border-t border-slate-800/80 pt-2"
          >
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setActiveTab(tab.key)}
                  className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                    isActive
                      ? 'border border-amber-500/50 bg-amber-500/15 text-amber-300'
                      : 'border border-transparent text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{tab.label}</span>
                  {typeof tab.badge === 'number' && tab.badge > 0 && (
                    <span className="rounded-full bg-red-500 px-1.5 py-0.5 font-mono text-[10px] font-bold leading-none text-white tabular-nums">
                      {tab.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-[1440px] px-4 py-5 sm:px-6">
        {error && (
          <div
            role="alert"
            className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-red-500/40 bg-red-950/30 px-4 py-3 text-xs text-red-200"
          >
            <div className="flex items-center gap-2">
              <AlertOctagon className="h-4 w-4 shrink-0 text-red-400" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              onClick={() => setError(null)}
              className="rounded border border-red-500/40 px-2 py-0.5 font-mono text-[11px] text-red-300 hover:bg-red-500/20"
            >
              Dismiss
            </button>
          </div>
        )}

        {activeTab === 'gate' && (
          <GateVerifier
            mode={mode}
            fixtures={fixtures}
            result={photoResult}
            loading={loading}
            onVerify={handleVerifyPhoto}
            onJumpToCascade={handleJumpToCascade}
          />
        )}

        <Suspense fallback={<TabFallback />}>
        {activeTab === 'audio' && (
          <AudioWalkVerifier
            mode={mode}
            fixtures={fixtures}
            result={audioResult}
            loading={loading}
            onVerify={handleVerifyAudio}
            onJumpToCascade={handleJumpToCascade}
          />
        )}

        {activeTab === 'cascade' && (
          <CascadeGantt
            baseline={baseline}
            cascade={cascadeResult}
            onSimulate={handleSimulateCascade}
            loading={loading}
          />
        )}

        {activeTab === 'radar' && (
          <RiskRadarPanel
            items={riskRadarItems}
            baselineHandoverDay={baselineDay ?? 0}
            onSelectMaterial={handleSelectMaterialFromRadar}
          />
        )}

        {activeTab === 'approvals' && (
          <ApprovalInbox
            items={approvals}
            loading={loading}
            onApprove={handleApprove}
            onRefresh={refreshGovernance}
          />
        )}

        {activeTab === 'audit' && (
          <AuditTrailTable
            auditTrail={auditTrail}
            onRefresh={refreshGovernance}
          />
        )}
        </Suspense>
      </main>

      {pdfModalMounted && (
        <Suspense fallback={null}>
          <PdfGuardModal
            open={pdfModalOpen}
            onClose={() => setPdfModalOpen(false)}
            fixtures={fixtures}
          />
        </Suspense>
      )}
    </div>
  );
}

export default App;
