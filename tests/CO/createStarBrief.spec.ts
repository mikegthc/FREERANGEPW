import { test, expect } from '@playwright/test';
import { constants } from 'node:buffer';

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
  await page.getByText('Select the starting point for').click();
  await page.locator('div').filter({ hasText: 'Start with SEO Brief Use an' }).nth(2).click();
  await page.locator('div').filter({ hasText: 'Start without SEO Brief No' }).nth(2).click();
  await page.locator('div').filter({ hasText: 'Start with SEO Brief Use an' }).nth(2).click();
  await page.getByText('Select', { exact: true }).click();
  await page.getByRole('option', { name: '#SB-263 lkw versicherung' }).click();
  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByText('Processing')).toBeVisible();
  await expect(page.getByText('draft').nth(1)).toBeVisible();
});
