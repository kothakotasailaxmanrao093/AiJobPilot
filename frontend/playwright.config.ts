/**
 * End-to-end tests: a real browser against the real API and a real MongoDB.
 *
 * Needs the API running (default http://localhost:8000, see e2e/README in
 * docs/TESTING.md) with EMAIL_BACKEND=console, and a super admin whose
 * credentials are in E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD. Vite is started
 * here and proxies /api to the API, as in development.
 *
 *   npm run e2e
 */
import { defineConfig, devices } from '@playwright/test'

const BASE_URL = process.env.E2E_BASE_URL ?? 'http://localhost:5173'

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: BASE_URL,
    trace: 'retain-on-failure',
    // Scans then see each screen settled, not halfway through an animation.
    reducedMotion: 'reduce',
    // Locally, use the installed Chrome; CI installs Playwright's Chromium.
    ...(process.env.CI ? {} : { channel: 'chrome' }),
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } },
    { name: 'phone', use: { ...devices['Pixel 7'] } },
  ],
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : { command: 'npx vite --port 5173 --strictPort', url: BASE_URL, reuseExistingServer: true, timeout: 60_000 },
})
