import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.fill(process.env.EMAIL_USER!);
  await passwordInput.fill(process.env.PASSWORD_USER!);
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('link', { name: 'Projects' }).click();
  await page.getByRole('textbox', { name: 'Search projects' }).click();
  await page.getByRole('textbox', { name: 'Search projects' }).fill('veer');
  await page.locator('.flex.items-center.justify-between.py-4').click();
  await page.getByRole('textbox', { name: 'Search projects' }).click();
  await page.getByRole('textbox', { name: 'Search projects' }).fill('kw');
  await page.locator('.flex.items-center.justify-between.py-4').click();
  await page.getByRole('textbox', { name: 'Search projects' }).click();
  await page.getByRole('textbox', { name: 'Search projects' }).fill('');
  await page.getByRole('textbox', { name: 'Search projects' }).fill('');
  await page.close();
});