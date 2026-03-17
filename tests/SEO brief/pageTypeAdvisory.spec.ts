import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('button', { name: 'Create Document' }).click();
  await page.getByRole('textbox', { name: 'Document Name (Optional)' }).click();
  await page.getByRole('textbox', { name: 'Document Name (Optional)' }).fill('Test Playwright Advisory');
  await page.getByRole('textbox', { name: 'Focus Keyword' }).click();
  await page.getByRole('textbox', { name: 'Focus Keyword' }).fill('lkw versicherung');
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).click();
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).fill('https://www.allianz.de/business/lkw-versicherung/');
  await page.getByRole('combobox').filter({ hasText: 'Select Page Type' }).click();
  await page.getByLabel('Advisory').getByText('Advisory').click();
  await page.getByRole('combobox').filter({ hasText: 'Select Country' }).click();
  await page.getByLabel('Germany', { exact: true }).getByText('Germany', { exact: true }).click();
  await page.getByRole('combobox').filter({ hasText: 'Select Language' }).click();
  await page.getByLabel('German', { exact: true }).getByText('German', { exact: true }).click();
  await page.getByRole('combobox').filter({ hasText: 'Allianz Germany (allianz.de' }).click();
  await page.getByLabel('Allianz Germany (allianz.de').getByText('Allianz Germany (allianz.de').click();
  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByRole('link', { name: 'SEO Briefs' })).toBeVisible();
  await expect(page.getByText('Processing')).toBeVisible({timeout:10000});
  await expect(page.getByText('draft').nth(1)).toBeVisible();
  });