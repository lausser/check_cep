// Hybrid fallback: try vision first, fall back to DOM selectors.
//
// Use typeByImageOr when you want image-based verification but need
// DOM resilience. If the image match fails (wrong viewport, template
// drift, etc.), it falls back to the first visible CSS selector.

import { test, expect } from '@playwright/test';
import { vision } from 'check-cep-vision';
import { cepLog } from 'check-cep-helpers';

test('fill form field with vision fallback to DOM', async ({ page }) => {
  await page.goto('form.html');

  // typeByImageOr: vision-first typing with DOM fallback.
  // - Template 'assets/name-row.png' shows the "Name" label + input together.
  // - clickOffset shifts the click from the label into the actual input field.
  // - If vision fails, it tries each CSS selector in order until one is visible.
  const result = await vision.typeByImageOr(
    page,
    'assets/name-row.png',
    'Alice',
    ['#name-input', 'input[name="name"]', '[data-testid="name-field"]'],
    {
      region: 'main',
      clickOffset: { x: 300, y: 21 },
    },
  );

  cepLog(`Name filled via ${result.strategy}`);
  // result.strategy is 'vision' or 'dom'
  await expect(page.locator('#name-input')).toHaveValue('Alice');

  // clickByImageOr: vision-first clicking with DOM fallback.
  // Note: candidates are Playwright Locator objects, not CSS strings.
  await vision.clickByImageOr(
    page,
    'assets/submit-btn.png',
    [page.getByRole('button', { name: 'Submit' }), page.locator('#submit')],
    { region: 'main' },
  );

  await expect(page).toHaveURL(/success/);
  await expect(page.locator('#greeting')).toHaveText('Thanks, Alice');
});
