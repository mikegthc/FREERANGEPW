import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto(process.env.BASE_URL!);
  const emailInput = page.getByRole('textbox', { name: 'Email' });
  const passwordInput = page.getByRole('textbox', { name: 'Password' });
  await emailInput.fill(process.env.EMAIL_USER!);
  await passwordInput.fill(process.env.PASSWORD_USER!);
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('button', { name: 'Create Project' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).fill('VersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttest');
  await page.getByRole('textbox', { name: 'Project Name' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).fill('VersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicheVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestrungsprojekttestVersicherungsprojekttest');
  await page.getByRole('button', { name: 'Create' }).click();
  await expect(page.getByText('Error Adding Project', { exact: true })).toBeVisible();
  await page.getByRole('alert', { name: 'Error Adding Project' }).click();
  await page.close();
});