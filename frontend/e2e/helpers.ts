import { Page, expect, APIRequestContext } from '@playwright/test';
import { randomBytes } from 'node:crypto';

export const API_URL = process.env.E2E_API_URL || 'http://localhost:8000';
export const API_BASE = `${API_URL}/api/v1`;

export function uniqueEmail(prefix: string): string {
  return `${prefix}+${randomBytes(4).toString('hex')}@example.com`;
}

export async function apiRegisterAndVerify(
  ctx: APIRequestContext,
  email: string,
  password = 'P@ssw0rd!Test',
  fullName = 'E2E User',
): Promise<void> {
  const reg = await ctx.post(`${API_BASE}/auth/register`, {
    data: { email, full_name: fullName, password },
  });
  expect(reg.status(), `register failed: ${await reg.text()}`).toBe(201);
  const { test_otp } = await reg.json() as { test_otp?: string };
  expect(test_otp, 'backend must be started with CDAP_TEST_RETURN_OTP=true').toBeTruthy();

  const verify = await ctx.post(`${API_BASE}/auth/verify-email`, { data: { email, otp: test_otp! } });
  expect(verify.status()).toBe(200);
}

export async function loginViaUI(page: Page, email: string, password = 'P@ssw0rd!Test'): Promise<void> {
  await page.goto('/login');
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/password/i).fill(password);
  await page.getByRole('button', { name: /log in/i }).click();
  await expect(page).toHaveURL(/\/app\/organizations/);
}

export async function createOrgViaUI(page: Page, name: string, slug: string): Promise<string> {
  await page.goto('/app/organizations/new');
  await page.getByLabel(/name/i).fill(name);
  await page.getByLabel(/slug/i).fill(slug);
  await page.getByRole('button', { name: /^create$/i }).click();
  await expect(page).toHaveURL(/\/app\/organizations\/([^/]+)\/decisions/);
  const url = page.url();
  const match = url.match(/\/app\/organizations\/([^/]+)\/decisions/);
  return match![1];
}