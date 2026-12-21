import { expect, test } from '@playwright/test';
import { PAGE_URL } from './functions';

// Ideal test for a consent dialog the intent tolerates ("If a cookie dialog
// appears, accept it"): a handler accepts it whenever it blocks an action, also
// when it appears a moment after loading, and the run records whether it did.
test('open the statement, accepting the cookie dialog if it appears', async ({ page }) => {
  let consentShown = false;
  await page.addLocatorHandler(page.getByRole('dialog', { name: 'Cookie consent' }), async (dialog) => {
    consentShown = true;
    await dialog.getByRole('button', { name: 'Accept all' }).click();
  });

  await test.step('open_statements_page', async () => {
    await page.goto(PAGE_URL);
    await expect(page.getByRole('button', { name: 'Open statement' })).toBeVisible();
  });

  await test.step('open_statement', async () => {
    await page.getByRole('button', { name: 'Open statement' }).click();
    await expect(page.locator('#statement')).toHaveText('Statement for November opened');
  });

  test.info().annotations.push({ type: 'consent_dialog', description: consentShown ? 'shown' : 'not shown' });
});
