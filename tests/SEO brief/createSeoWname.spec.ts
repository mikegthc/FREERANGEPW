import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.fill(process.env.EMAIL_USER!);
  await passwordInput.fill(process.env.PASSWORD_USER!);
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('button', { name: 'Create Document' }).click();
  await page.getByRole('textbox', { name: 'Document Name (Optional)' }).click();
  await page.getByRole('textbox', { name: 'Focus Keyword' }).click();
  await page.getByRole('textbox', { name: 'Focus Keyword' }).fill('hauskredit');
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).click();
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).fill('https://www.allianz.de/recht-und-eigentum/baufinanzierung/hauskredit/');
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
  await page.close();
  });