import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await expect(page.getByText('This is not a valid email.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Login' })).toBeVisible();
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).press('Enter');
});