import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('link', { name: 'Projects' }).click();
  await expect(page.getByRole('button', { name: '2' })).toBeVisible();
  await expect(page.locator('tr:nth-child(4) > td:nth-child(4) > div > .inline-flex')).toBeVisible();
  await page.locator('tr:nth-child(4) > td:nth-child(4) > div > .inline-flex').click();
  await page.getByRole('link', { name: 'Projects' }).click();
  await page.getByRole('button', { name: '2' }).click();
  await expect(page.getByRole('button', { name: 'vee' })).toBeVisible();
  await page.goto('https://azcont-dev.digital-loop.com/?page=seo_brief&project_id=15');
});