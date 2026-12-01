import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  timeout: 45000,
  expect: { timeout: 3000 },
  use: {
    headless: true,
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    video: 'on',
    screenshot: 'only-on-failure',
    launchOptions: { slowMo: 400 },
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});
