import { existsSync } from 'node:fs';
import * as path from 'node:path';
import { pathToFileURL } from 'node:url';

// Package layout: this folder sits at the package root next to journey/ and probes/.
const ROOT = path.resolve(__dirname, '..');
const envFile = path.join(ROOT, '.env');
if (existsSync(envFile)) process.loadEnvFile(envFile);

export const pageUrl = (rel: string) => pathToFileURL(path.join(ROOT, rel)).href;
export const asset = (name: string) => path.join(ROOT, 'assets', name);

/** "€ 4,250.00" -> "4250.00" */
export const toNumber = (formatted: string): string => formatted.replace(/[^\d.]/g, '');

export function credentials(): { user: string; pass: string } {
  const user = process.env.DEMO_USER;
  const pass = process.env.DEMO_PASS;
  if (!user || !pass) throw new Error('DEMO_USER / DEMO_PASS missing (.env or --environ)');
  return { user, pass };
}
