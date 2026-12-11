/**
 * Starter check "acme/portal": an employee orders hardware in the demo portal
 * (a German web shop). Sign in, fill the basket, pick a delivery point on a
 * drawn floor plan by its picture, wait for the approval, sign out.
 *
 * Each test.step() shows up as its own timing in the monitoring.
 * The demo account is public and protects nothing.
 *
 * Reference images: 1280x720 viewport, deviceScaleFactor 1. They are copies of
 * demo-portal/check/assets/.
 */
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';

const PORTAL_URL = process.env.PORTAL_URL
  || 'https://lausser.github.io/check_cep/demo_webapp/index.html';
const asset = (name: string) => path.join(__dirname, 'assets', name);

test('order in the demo portal', async ({ page }) => {
  await test.step('login', async () => {
    await page.goto(PORTAL_URL);
    await page.getByLabel('Benutzername').fill('mmuster');
    await page.getByLabel('Passwort').fill('demo');
    await page.getByRole('button', { name: 'Anmelden' }).click();
    await expect(page.getByRole('heading', { name: 'Katalog' })).toBeVisible();
  });

  await test.step('basket', async () => {
    for (const item of ['Notebook 14 Zoll', 'Monitor 27 Zoll', 'Tastatur']) {
      await page.getByRole('button', { name: `In den Warenkorb: ${item}` }).click();
    }
    await expect(page.getByTestId('basket-count')).toHaveText('3');
  });

  // Opened exactly once, so a rare error (?rare404) is rolled once per run.
  await test.step('order form', async () => {
    await page.getByRole('link', { name: 'Bestellung' }).click();
    const form = page.getByRole('button', { name: 'Verbindlich bestellen' });
    const notFound = page.getByTestId('not-found');
    await expect(form.or(notFound).filter({ visible: true })).toBeVisible();
    await expect(notFound, 'the portal shows its 404 page').toBeHidden({ timeout: 1000 });
    await page.getByLabel('Kostenstelle').fill('4711');
  });

  await test.step('delivery point', async () => {
    const plan = page.locator('canvas');
    await plan.scrollIntoViewIfNeeded();
    const region = await plan.boundingBox();
    expect(region).not.toBeNull();
    await vision.clickByImage(page, asset('lab.png'), { region: region! });
    await expect(page.getByTestId('delivery-point')).toHaveText('Labor');
  });

  await test.step('submit and approval', async () => {
    // Started before the click, so slowMo cannot outlast the pending state.
    const pending = page.waitForFunction(() => {
      const status = document.querySelector('[data-testid="status"]');
      return status && status.textContent!.includes('ausstehend')
        && document.querySelector('[data-testid="reference"]')!.textContent;
    });
    await page.getByRole('button', { name: 'Verbindlich bestellen' }).click();
    const reference = await (await pending).jsonValue() as string;
    expect(reference).toMatch(/^REQ-[0-9A-Z]{8}$/);
    await expect(page.getByTestId('status')).toContainText('Genehmigt');
    await expect(page.getByTestId('reference')).toHaveText(reference);
  });

  await test.step('sign out', async () => {
    await page.getByRole('button', { name: 'Abmelden' }).click();
    await expect(page.getByRole('heading', { name: 'Anmeldung' })).toBeVisible();
  });
});
