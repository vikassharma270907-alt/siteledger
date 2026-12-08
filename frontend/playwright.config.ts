import { defineConfig, devices } from '@playwright/test';
import os from 'node:os';
import path from 'node:path';

// Each run gets its own SQLite databases and media directory so it never touches backend/data.
const runDir = path.join(os.tmpdir(), `siteledger-e2e-${Date.now()}`);
const inheritedEnv = Object.fromEntries(
  Object.entries(process.env).filter((entry): entry is [string, string] => entry[1] !== undefined),
);

const API_URL = 'http://localhost:8000';

export default defineConfig({
  testDir: './e2e',
  // Offline OCR runs on the CPU and takes seconds per photo, so allow for it.
  timeout: 120_000,
  expect: { timeout: 60_000 },
  // One worker: the scenarios share one backend and its approval inbox.
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : [['list']],
  use: {
    baseURL: 'http://localhost:4173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      name: 'api',
      command: 'uv run uvicorn app.main:app --port 8000',
      cwd: '../backend',
      url: `${API_URL}/api/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
      env: {
        ...inheritedEnv,
        SITELEDGER_TEMP_DIR: path.join(runDir, 'media'),
        SITELEDGER_DB_PATH: path.join(runDir, 'siteledger.db'),
        SITELEDGER_CHECKPOINT_DB: path.join(runDir, 'checkpoints.db'),
        // Offline deterministic mode only: no model key reaches the E2E backend.
        GEMINI_API_KEY: '',
        GOOGLE_API_KEY: '',
      },
    },
    {
      name: 'web',
      command: 'npm run build && npx vite preview --port 4173 --strictPort',
      url: 'http://localhost:4173',
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
  ],
});
