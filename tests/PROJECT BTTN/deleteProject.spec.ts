import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('link', { name: 'Projects' }).click();
  await expect(page.getByRole('row', { name: /veer/i }).getByLabel('Actions')).toBeVisible();
  await page.getByRole('row', { name: /veer/i }).getByLabel('Actions').click();
  await page.getByRole('menuitem', { name: 'Delete' }).click();
  await page.getByRole('button', { name: 'Cancel' }).click();
  await page.getByRole('row', { name: /veer/i }).getByLabel('Actions').click();
  await page.getByRole('menuitem', { name: 'Delete' }).click();
  await page.getByRole('button', { name: 'Delete' }).click();
});