import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.click();
  await emailInput.press('ControlOrMeta+V');
  await emailInput.fill(process.env.EMAIL_USER!);
  await passwordInput.click();
  await passwordInput.press('ControlOrMeta+V');
  await passwordInput.fill(process.env.PASSWORD_USER!);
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
  await page.close();
  });