import { defineConfig } from '@playwright/test';

// Ideal-test config: the check_cep defaults (1280x720, headless, chromium).
export default defineConfig({
  testDir: '.',
  timeout: 30000,
  use: {
    headless: true,
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});
