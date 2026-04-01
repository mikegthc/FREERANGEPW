import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.fill(process.env.EMAIL_USER!);
  await passwordInput.fill(process.env.PASSWORD_USER!);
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
  await page.close();
});