import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.fill(process.env.EMAIL_USER!);
  await passwordInput.fill(process.env.PASSWORD_USER!);
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('link', { name: 'Projects' }).click();
  await expect(page.getByRole('cell', { name: 'Versicherungsprojekttest' }).first()).toBeVisible();
  await page.locator('#radix-vue-dropdown-menu-trigger-v-1-3').click();
  await page.getByRole('menuitem', { name: 'Rename' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).fill('Versicherungsprojekttestf');
  await page.getByRole('textbox', { name: 'Project Name' }).click();
  await page.getByRole('button', { name: 'Rename' }).click();
  await expect(page.getByRole('cell', { name: 'Versicherungsprojekttestf' })).toBeVisible();
  await page.getByText('Versicherungsprojekttestf').click();
  await page.close();
});