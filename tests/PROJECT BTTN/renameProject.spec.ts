import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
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
});