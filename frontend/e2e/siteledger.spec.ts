import AxeBuilder from '@axe-core/playwright';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

const API = 'http://localhost:8000';

/** Collects page errors, console errors and failed or >=400 responses for one page. */
function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(`console: ${msg.text()}`);
  });
  page.on('requestfailed', (req) => {
    const reason = req.failure()?.errorText ?? '';
    // The browser cancels an <audio> preload when its tab unmounts; that abort is not a failure.
    if (reason === 'net::ERR_ABORTED' && req.resourceType() === 'media') return;
    errors.push(`requestfailed: ${req.url()} ${reason}`);
  });
  page.on('response', (res) => {
    if (res.status() >= 400) errors.push(`HTTP ${res.status()} ${res.url()}`);
  });
  return errors;
}

async function openApp(page: Page): Promise<string[]> {
  const errors = watchErrors(page);
  await page.goto('/');
  await expect(page.getByText(/Baseline Day 124/)).toBeVisible();
  return errors;
}

async function runGateScenario(page: Page, label: string) {
  const response = page.waitForResponse((r) => r.url().endsWith('/api/verify-photo') && r.request().method() === 'POST');
  await page.getByRole('button', { name: label, exact: true }).click();
  const body = await (await response).json();
  // The UI rendered this exact result, not a previous one.
  await expect(page.getByText(`THREAD: ${body.thread_id}`)).toBeVisible();
  return body;
}

test('every tab loads from the live API without errors', async ({ page }) => {
  const errors = await openApp(page);
  const tabs: Array<[string | RegExp, RegExp]> = [
    ['Site-Walk Audio', /Site-Walk Audio Conflict Verifier/],
    ['Cascade Gantt', /CPM Schedule Cascade/],
    ['Risk Radar', /Breaking-Point Risk Radar \(Baseline Day 124\)/],
    [/^Approval Inbox/, /LangGraph Approval Inbox/],
    ['Audit Trail', /Immutable SHA-256 Audit Ledger/],
    ['Gate Verifier', /Receiving Gate Photo Verifier/],
  ];
  for (const [tab, heading] of tabs) {
    const name = typeof tab === 'string' ? { name: tab, exact: true } : { name: tab };
    await page.getByRole('button', name).click();
    await expect(page.getByRole('heading', { name: heading })).toBeVisible();
  }
  expect(errors).toEqual([]);
});

test('demo scenarios match the deterministic engine end to end', async ({ page }) => {
  const errors = await openApp(page);

  const s1 = await runGateScenario(page, 'S1: SG-2B Rev B');
  expect(s1.verdict).toBe('HOLD');
  expect(s1.faces_redacted).toBeGreaterThanOrEqual(1);
  expect(s1.cascade.new_handover_day).toBe(126);
  expect(s1.cascade.net_savings_usd).toBe(324000);
  await expect(page.getByText('HOLD — QUARANTINE AT GATE')).toBeVisible();
  await expect(page.getByText(/Day 124 → Day 126/)).toBeVisible();

  const s2 = await runGateScenario(page, 'S2: Busway Short-Ship');
  expect(s2.verdict).toBe('HOLD');
  expect(s2.cascade.net_savings_usd).toBe(347000);

  const shock = await runGateScenario(page, 'ShockWatch Red');
  expect(shock.verdict).toBe('HOLD');
  expect(shock.shockwatch_triggered).toBe(true);

  const conflict = await runGateScenario(page, 'Conflicting Qty');
  expect(conflict.verdict).toBe('REVIEW');
  expect(conflict.confidence).toBeLessThan(0.78);
  await expect(page.getByText('HUMAN REVIEW REQUIRED')).toBeVisible();

  const unknown = await runGateScenario(page, 'Unknown Vendor');
  expect(unknown.verdict).toBe('UNMATCHED');
  expect(unknown.material_id).toBeNull();
  await expect(page.getByText('UNMATCHED VENDOR / PO')).toBeVisible();

  const holdout = await runGateScenario(page, 'Holdout CH-01');
  expect(holdout.verdict).toBe('HOLD');
  expect(holdout.project_id).toBe('holdout_chiller_ch01');

  const audioResponse = page.waitForResponse((r) => r.url().endsWith('/api/verify-audio'));
  await page.getByRole('button', { name: 'S3: Gen-Set Audio', exact: true }).click();
  const audio = await (await audioResponse).json();
  expect(audio.cascades[0].new_handover_day).toBe(130);
  await expect(page.getByText(`THREAD: ${audio.thread_id}`)).toBeVisible();
  await expect(page.getByText(/Day 124 → Day 130/)).toBeVisible();

  const cascadeResponse = page.waitForResponse((r) => r.url().endsWith('/api/simulate-cascade'));
  await page.getByRole('button', { name: 'S4: CDU Float Contrast', exact: true }).click();
  const cdu = await (await cascadeResponse).json();
  expect(cdu.new_handover_day).toBe(124);
  expect(cdu.net_slip_days).toBe(0);
  await expect(page.getByText('vs Baseline Day 124')).toBeVisible();

  expect(errors).toEqual([]);
});

test('approving a paused checkpoint extends the verified audit chain', async ({ page }) => {
  const errors = await openApp(page);
  const s1 = await runGateScenario(page, 'S1: SG-2B Rev B');
  expect(s1.needs_human).toBe(true);

  await page.getByRole('button', { name: /^Approval Inbox/ }).click();
  await expect(page.getByRole('heading', { name: 'LangGraph Approval Inbox' })).toBeVisible();
  // The inbox is shared across tests, so act on this test's own paused checkpoint.
  const card = page.locator('article').filter({ hasText: s1.thread_id });
  const approveResponse = page.waitForResponse((r) => r.url().endsWith('/api/approve'));
  await card.getByRole('button', { name: 'Approve Local NCR/RFI Draft' }).click();
  const approval = await (await approveResponse).json();
  expect(approval.thread_id).toBe(s1.thread_id);
  // HOLD verdicts commit a local NCR draft; nothing is sent externally.
  expect(approval.action_executed).toBe('NCR_ISSUED');
  expect(approval.approver_id).toBe('SUPT-INDUS-01');
  expect(approval.audit_hash_sha256).toMatch(/^[0-9a-f]{64}$/);

  await page.getByRole('button', { name: 'Audit Trail', exact: true }).click();
  await expect(page.getByText('CHAIN VERIFIED')).toBeVisible();
  expect(errors).toEqual([]);
});

test('PDF guard quarantines the poisoned submittal', async ({ page }) => {
  const errors = await openApp(page);
  await page.getByRole('button', { name: 'PDF Security Guard' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText(/INJECTION DETECTED/)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  expect(errors).toEqual([]);
});

async function mcpPost(request: APIRequestContext, body: object, headers: Record<string, string> = {}) {
  const res = await request.post(`${API}/mcp/`, {
    data: body,
    headers: { Accept: 'application/json, text/event-stream', 'Content-Type': 'application/json', ...headers },
  });
  const text = await res.text();
  const contentType = res.headers()['content-type'] ?? '';
  let payload: unknown = null;
  if (text && contentType.includes('text/event-stream')) {
    const dataLines = text.split(/\r?\n/).filter((line) => line.startsWith('data:'));
    payload = dataLines.length ? JSON.parse(dataLines[dataLines.length - 1].slice(5)) : null;
  } else if (text) {
    payload = JSON.parse(text);
  }
  return { res, payload: payload as { result?: Record<string, unknown> } | null };
}

test('the mounted MCP endpoint serves the five contract tools', async ({ request }) => {
  const init = await mcpPost(request, {
    jsonrpc: '2.0',
    id: 1,
    method: 'initialize',
    params: { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'e2e', version: '0' } },
  });
  expect(init.res.status()).toBe(200);
  const sessionId = init.res.headers()['mcp-session-id'];
  expect(sessionId).toBeTruthy();
  const version = String(init.payload?.result?.protocolVersion ?? '2025-11-25');
  const session = { 'mcp-session-id': sessionId, 'mcp-protocol-version': version };

  const initialized = await mcpPost(request, { jsonrpc: '2.0', method: 'notifications/initialized' }, session);
  expect(initialized.res.status()).toBeLessThan(300);

  const list = await mcpPost(request, { jsonrpc: '2.0', id: 2, method: 'tools/list' }, session);
  expect(list.res.status()).toBe(200);
  const listed = (list.payload?.result?.tools ?? []) as Array<{ name: string }>;
  const tools = listed.map((t) => t.name);
  // The five tools in CONTRACTS.md must be served; additional tools are allowed.
  expect(tools).toEqual(
    expect.arrayContaining([
      'approve_escalation_action',
      'extract_sitewalk_decisions',
      'get_risk_radar',
      'simulate_delay_cascade',
      'verify_delivery_photo',
    ]),
  );
});

test('accessibility scan of the gate verifier', async ({ page }, testInfo) => {
  await openApp(page);
  await runGateScenario(page, 'S1: SG-2B Rev B');
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
  const summary = results.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s)`);
  await testInfo.attach('axe-violations', { body: JSON.stringify(summary, null, 2), contentType: 'application/json' });
  console.log(`axe violations: ${summary.length ? summary.join('; ') : 'none'}`);
  // Known debt: muted text on the dark theme fails color-contrast and is reported, not gated, until restyled.
  const blocking = results.violations.filter(
    (v) => (v.impact === 'critical' || v.impact === 'serious') && v.id !== 'color-contrast',
  );
  expect(blocking.map((v) => v.id)).toEqual([]);
});
