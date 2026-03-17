import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByRole('textbox', { name: 'Email' }).fill('suite-admin@digital-loop.com');
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.getByRole('textbox', { name: 'Password' }).fill('Dloop.123!');
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('button', { name: 'Create Document' }).click();
  await page.getByRole('textbox', { name: 'Document Name (Optional)' }).click();
  await page.getByRole('textbox', { name: 'Document Name (Optional)' }).fill('Versicherungsprojekttest');
  await page.getByRole('textbox', { name: 'Focus Keyword' }).click();
  await page.getByRole('textbox', { name: 'Focus Keyword' }).fill('deutsches Essen');
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).click();
  await page.getByRole('textbox', { name: 'What is the URL you want to' }).fill('https://www.google.com/url?sa=t&source=web&rct=j&opi=89978449&url=https://www.lecker.de/deutsche-kueche-rezepte-fuer-typisch-deutsches-essen-51414.html&ved=2ahUKEwj2p4LOnYmTAxW6TDABHY8EMoUQFnoECHkQAQ&usg=AOvVaw1eX_6bZnbULCB-rT0FGUSp');
  await page.getByRole('combobox').filter({ hasText: 'Select Page Type' }).click();
  await page.getByLabel('Product').getByText('Product').click();
  await page.getByRole('combobox').filter({ hasText: 'Select Country' }).click();
  await page.getByLabel('Germany', { exact: true }).getByText('Germany', { exact: true }).click();
  await page.getByRole('combobox').filter({ hasText: 'Select Language' }).click();
  await page.getByLabel('German', { exact: true }).getByText('German', { exact: true }).click();
  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByText('Versicherungsprojekttest')).toBeVisible();
});