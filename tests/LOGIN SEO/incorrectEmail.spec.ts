import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.click();
  await emailInput.fill('suite-admin@');
  await passwordInput.click();
  await passwordInput.fill(process.env.PASSWORD_USER!);
  await expect(page.getByText('This is not a valid email.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Login' })).toBeVisible();
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).press('Enter');
  await page.close()
});