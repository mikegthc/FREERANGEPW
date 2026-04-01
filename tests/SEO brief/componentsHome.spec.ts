import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.fill(process.env.EMAIL_USER!);
  await passwordInput.fill(process.env.PASSWORD_USER!);
  await page.getByRole('button', { name: 'Login' }).click();
  await expect(page.getByRole('link', { name: 'SEO Briefs' })).toBeVisible();
  await expect(page.getByText('SEO BriefCreate Document')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'SEO Brief' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Create Document' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Search documents' })).toBeVisible();
  await expect(page.getByRole('combobox').filter({ hasText: 'Allianz Germany (allianz.de)' })).toBeVisible();
  await expect(page.getByRole('combobox').filter({ hasText: 'Project' })).toBeVisible();
  await expect(page.getByRole('combobox').filter({ hasText: 'Language' })).toBeVisible();
  await expect(page.getByRole('combobox').filter({ hasText: 'Status' })).toBeVisible();
  await expect(page.getByRole('columnheader', { name: 'Document' })).toBeVisible();
  await expect(page.getByRole('columnheader', { name: 'Project' })).toBeVisible();
  await expect(page.getByRole('columnheader', { name: 'Team' })).toBeVisible();
  await expect(page.getByRole('columnheader', { name: 'Created', exact: true })).toBeVisible();
  await expect(page.getByRole('columnheader', { name: 'Status' })).toBeVisible();
  await expect(page.getByRole('row', { name: 'Document Project Created by' }).getByLabel('Actions')).toBeVisible();
  await page.close();
  });