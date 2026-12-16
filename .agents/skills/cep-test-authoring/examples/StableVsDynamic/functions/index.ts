import * as path from 'node:path';
import { pathToFileURL } from 'node:url';

// The probe page sits in the workspace next to the test, as the intent's
// Target URL says.
const WORKSPACE = path.resolve(__dirname, '..');

export const PAGE_URL = pathToFileURL(
  path.join(WORKSPACE, 'probes/stable-vs-dynamic/index.html'),
).href;
