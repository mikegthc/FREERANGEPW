import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('link', { name: 'SEO briefs' }).click({timeout:10000});
  await page.getByRole('link', { name: 'Content Optimizer' }).click({timeout:10000});
  const btnCreate = page.getByRole('button', {name:'Create Document'});
  await expect(btnCreate).toBeEnabled({timeout:10000})
  await expect(page.getByRole('button', { name: 'Create Document' })).toBeVisible();
  await page.getByRole('button', { name: 'Create Document' }).click({force:true, timeout:10000});
  await page.getByRole('button', { name: 'Create Document' }).click();
  const dialogo = page.getByRole('dialog',{name:/Create a Content Optimization/i})
  await expect(dialogo).toBeVisible({timeout:10000});
  await expect(dialogo.locator('h2')).toContainText('Create a Content Optimization Document')
  await page.getByText('Start without SEO Brief').click();
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByRole('textbox', { name: 'Document Name (Optional)' }).click();
  await page.getByRole('textbox', { name: 'Document Name (Optional)' }).press('ControlOrMeta+V');
  await page.getByRole('textbox', { name: 'Document Name (Optional)' }).fill('lkw versicherung CO PLY2');
  await page.getByRole('textbox', { name: 'Focus Keyword' }).click();
  await page.getByRole('textbox', { name: 'Focus Keyword' }).press('ControlOrMeta+V');
  await page.getByRole('textbox', { name: 'Focus Keyword' }).fill('lkw versicherung');
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).click();
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).press('ControlOrMeta+V');
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).fill('https://www.allianz.de/business/lkw-versicherung/');
  await page.getByRole('combobox').filter({ hasText: 'Select Page Type' }).click();
  await page.getByLabel('Landing').getByText('Landing').click();
  await page.getByRole('combobox').filter({ hasText: 'Select Country' }).click();
  await page.getByLabel('Germany', { exact: true }).getByText('Germany', { exact: true }).click();
  await page.getByRole('combobox').filter({ hasText: 'Select Language' }).click();
  await page.getByRole('option', { name: 'German' }).click();
  await page.getByRole('combobox').filter({ hasText: 'Allianz Germany (allianz.de' }).click();
  await page.getByLabel('Allianz Germany (allianz.de').getByText('Allianz Germany (allianz.de').click();
  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByText('Processing')).toBeVisible();
  await expect(page.getByText('draft').nth(1)).toBeVisible();
  });