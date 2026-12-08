import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { DeliveryVerificationResult } from '../api';
import { GateVerifier } from './GateVerifier';

function makeResult(overrides: Partial<DeliveryVerificationResult> = {}): DeliveryVerificationResult {
  return {
    schema_version: '1.0',
    synthetic: true,
    project_id: 'indus_dc1',
    observation_id: 'OBS-TEST',
    verdict: 'MATCH',
    po_id: 'PO-2026-0108',
    material_id: 'MAT-MVSWG',
    field_diffs: [],
    citations: [],
    confidence: 0.85,
    confidence_reasons: [],
    faces_redacted: 0,
    privacy_blocked: false,
    shockwatch_triggered: false,
    mode_used: 'offline',
    fallback_reason: null,
    latency_ms: 12.5,
    estimated_cost_usd: 0,
    needs_human: false,
    thread_id: 'THR-TEST',
    redacted_image_id: null,
    recommended_action: 'Accept MAT-MVSWG delivery at Bay A.',
    cascade: null,
    ...overrides,
  };
}

function renderVerifier(result: DeliveryVerificationResult) {
  return render(
    <GateVerifier
      mode="hybrid"
      fixtures={[]}
      result={result}
      loading={false}
      onVerify={vi.fn()}
      onJumpToCascade={vi.fn()}
    />,
  );
}

describe('GateVerifier', () => {
  it('states why hybrid extraction fell back to offline', () => {
    renderVerifier(
      makeResult({
        mode_used: 'offline_fallback',
        fallback_reason: 'Visible fallback to offline OCR: Gemini API error 401 UNAUTHENTICATED: API key not valid.',
      }),
    );
    const notice = screen.getByRole('status');
    expect(notice).toHaveTextContent('Hybrid extraction did not run');
    expect(notice).toHaveTextContent('401 UNAUTHENTICATED');
  });

  it('shows no fallback notice for a plain offline run', () => {
    renderVerifier(makeResult());
    expect(screen.queryByText(/Hybrid extraction did not run/)).not.toBeInTheDocument();
  });

  it('renders the verdict and the measured telemetry from the result', () => {
    renderVerifier(makeResult({ verdict: 'HOLD', needs_human: true, confidence: 0.799, latency_ms: 4625.1 }));
    expect(screen.getByText('HOLD')).toBeInTheDocument();
    expect(screen.getByText('4625.1 ms')).toBeInTheDocument();
  });
});
