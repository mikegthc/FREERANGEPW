import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).press('ControlOrMeta+V');
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).press('ControlOrMeta+V');
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await page.getByRole('button', { name: 'Login' }).click();
  await expect(page.getByRole('link', { name: 'Projects' })).toBeVisible();
  await page.getByRole('link', { name: 'Projects' }).click();
  await expect(page.getByRole('button', { name: 'Create Project' })).toBeVisible();
  await page.getByRole('button', { name: 'Create Project' }).click();
  await page.getByRole('heading', { name: 'Create New Project' }).click();
  await page.getByText('Enter a name for your new').click();
  await page.getByText('Project Name', { exact: true }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).click();
  await page.getByText('Required').click();
  await page.getByRole('button', { name: 'Create' }).click();
  await page.getByRole('button', { name: 'Cancel' }).click();
  });