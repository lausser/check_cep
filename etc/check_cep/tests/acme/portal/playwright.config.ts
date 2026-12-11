import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './',
  // spectate runs (slowMo) need more time
  timeout: process.env.CEP_SLOW_MO ? 280000 : 50000,
  retries: 0,
  use: {
    headless: true,
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    screenshot: { mode: 'only-on-failure', fullPage: true },
  },
  projects: [
    { name: 'chromium', use: { browserName: 'chromium' } },
  ],
});
