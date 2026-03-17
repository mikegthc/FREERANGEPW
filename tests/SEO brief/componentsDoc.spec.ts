import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await page.getByRole('button', { name: 'Login' }).click();
  await expect(page.locator('.flex.items-center.gap-4').first()).toBeVisible();
  await expect(page.locator('.bg-blue-50').first()).toBeVisible();
  await expect(page.locator('.lucide.w-6').first()).toBeVisible();
  await expect(page.getByText('#SB-278')).toBeVisible();
  await expect(page.getByText('hauskreditde', { exact: true })).toBeVisible();
  await expect(page.getByRole('cell', { name: '#SB-278'}).getByLabel('Country: Germany').first()).toBeVisible();
  await expect(page.locator('div').filter({ hasText: /^hauskredit$/ }).first()).toBeVisible();
  await expect(page.getByText('hauskredit').nth(1)).toBeVisible();
  await expect(page.getByText('https://www.allianz.de/recht-').first()).toBeVisible();
  await expect(page.locator('tbody')).toContainText('https://');
  await expect(page.locator('div').filter({ hasText: /^vee$/ })).toBeVisible();
  await expect(page.locator('div').filter({ hasText: /^AG$/ }).first()).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Allianz Germany' }).first()).toBeVisible();
  await expect(page.getByRole('cell', { name: 'hours ago' })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'completed' }).first()).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Actions' }).first()).toBeVisible();
});