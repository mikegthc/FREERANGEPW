import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://azcont-dev.digital-loop.com/login');
  await expect(page.getByRole('img', { name: 'Digital Loop Logo' })).toBeVisible();
  await page.locator('div').nth(4).click();
  await page.locator('div').filter({ hasText: 'LoginEmailPassword Login' }).nth(4).click();
  await page.locator('h1').click();
  await page.locator('div').filter({ hasText: /^Login$/ }).click();
  await page.getByText('Email').click();
  await page.getByText('LoginEmailPassword Login').click();
  await page.locator('div').filter({ hasText: /^Email$/ }).click();
  await page.getByRole('textbox', { name: 'Email' }).click();
  await page.getByText('Password').click();
  await page.getByText('Required').click();
  await page.getByRole('textbox', { name: 'Password' }).click();
  await page.locator('#radix-v-0-1-form-item-message').click();
  await page.getByText('EmailRequiredPasswordRequired').click();
  await page.getByRole('button', { name: 'Login' }).click();
  await page.getByRole('button', { name: 'Version 803af50d' }).click();
});