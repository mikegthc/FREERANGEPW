import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login?redirect=/projects');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('button', { name: 'Create Project' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).fill('VersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttest');
  await page.getByRole('textbox', { name: 'Project Name' }).click();
  await page.getByRole('textbox', { name: 'Project Name' }).fill('VersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicheVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestVersicherungsprojekttestrungsprojekttestVersicherungsprojekttest');
  await page.getByRole('button', { name: 'Create' }).click();
  await expect(page.getByText('Error Adding Project', { exact: true })).toBeVisible();
  await page.getByRole('alert', { name: 'Error Adding Project' }).click();
});