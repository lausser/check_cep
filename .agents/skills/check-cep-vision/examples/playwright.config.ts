// Standard render baseline for check-cep-vision template matching.
// Templates must be captured under these same conditions (see
// capture-templates.mjs). The examples open the local fixture pages through
// baseURL, so they run offline: `npx playwright test` in this folder.
import * as path from 'node:path';
import { pathToFileURL } from 'node:url';
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  testMatch: '*.ts',
  testIgnore: 'playwright.config.ts',
  use: {
    baseURL: pathToFileURL(path.join(__dirname, 'fixture')).href + '/',
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    launchOptions: {
      args: ['--force-device-scale-factor=1'],
    },
  },
});
