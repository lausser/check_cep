import { defineConfig } from '@playwright/test';

// Stands in for a packaged test: an authoring session on a host with
// LANG=de_AT.UTF-8 and time zone Europe/Vienna wrote these values.
export default defineConfig({
  testDir: '.',
  timeout: 30000,
  use: {
    headless: true,
    viewport: { width: 1280, height: 720 },
    locale: process.env.CEP_LOCALE || 'de-AT',
    timezoneId: process.env.CEP_TIMEZONE || 'Europe/Vienna',
  },
  webServer: { command: 'python3 server.py 8765', url: 'http://127.0.0.1:8765/shop', reuseExistingServer: true },
});
