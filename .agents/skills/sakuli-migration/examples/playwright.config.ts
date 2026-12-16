// Render baseline of the migrated tests (the same as check-cep-vision's):
// 1280x720, device scale factor 1. The examples open the local fixture pages
// through baseURL, so they run offline: `npx playwright test` in this folder.
import * as path from 'node:path';
import { pathToFileURL } from 'node:url';
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  testMatch: '*.ts',
  testIgnore: ['playwright.config.ts', 'functions/**'],
  use: {
    baseURL: pathToFileURL(path.join(__dirname, 'fixture')).href + '/',
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
  },
});
