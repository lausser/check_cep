import { existsSync } from 'node:fs';
import * as path from 'node:path';
import { pathToFileURL } from 'node:url';

// The workspace is this test's folder: the journey pages sit next to the
// test (journey/), exactly as the intent's Target URL says.
const WORKSPACE = path.resolve(__dirname, '..');

export const journeyUrl = (page: string) =>
  pathToFileURL(path.join(WORKSPACE, 'journey', page)).href;

export const LANDING_URL = journeyUrl('index.html');

// Credentials come from the environment (check_cep --environ DEMO_USER ...)
// or from the workspace .env; there is no hardcoded fallback.
const ENV_FILE = path.join(WORKSPACE, '.env');
if (existsSync(ENV_FILE)) process.loadEnvFile(ENV_FILE);

export function credential(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set: pass --environ ${name} or put it into .env`);
  return value;
}

/** Strip a formatted currency string ("€ 4,250.00") to a bare number ("4250.00"). */
export const toNumber = (formatted: string): string =>
  formatted.replace(/[^\d.]/g, '');
