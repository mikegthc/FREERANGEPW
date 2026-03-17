import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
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
  });