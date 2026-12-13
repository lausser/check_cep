// Vision benchmark harness (spec 032, contracts/bench-cli.md "Harness behaviour").
// One worker, no retries, deviceScaleFactor 1; the viewport is set per case to
// the case's screenshot size. Only bench.test.ts is a Playwright test here: the
// *.test.mjs files next to it are node --test suites for the merger/classifier.
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  testMatch: 'bench.test.ts',
  workers: 1,
  retries: 0,
  fullyParallel: false,
  use: {
    headless: true,
    browserName: 'chromium',
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
  },
});
