import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.fill(process.env.EMAIL_USER!);
  await passwordInput.fill(process.env.PASSWORD_USER!);
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('link', { name: 'Projects' }).click();
  await expect(page.getByRole('row', { name: /veer/i }).getByLabel('Actions')).toBeVisible();
  await page.getByRole('row', { name: /veer/i }).getByLabel('Actions').click();
  await page.getByRole('menuitem', { name: 'Delete' }).click();
  await page.getByRole('button', { name: 'Cancel' }).click();
  await page.getByRole('row', { name: /veer/i }).getByLabel('Actions').click();
  await page.getByRole('menuitem', { name: 'Delete' }).click();
  await page.getByRole('button', { name: 'Delete' }).click();
  await page.close();
});