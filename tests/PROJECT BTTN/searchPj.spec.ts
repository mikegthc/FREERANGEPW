import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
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
});