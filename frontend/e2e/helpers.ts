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

export async function apiInviteAndAccept(
  ctx: APIRequestContext,
  ownerToken: string,
  orgId: string,
  inviteeEmail: string,
  role: 'reviewer' | 'member' | 'viewer',
  inviteePassword = 'P@ssw0rd!Test',
): Promise<string> {
  const invite = await ctx.post(`${API_BASE}/organizations/${orgId}/invitations`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: { email: inviteeEmail, role },
  });
  expect(invite.status()).toBe(201);

  const emailRes = await ctx.get(`${API_BASE}/test/last-email?to=${encodeURIComponent(inviteeEmail)}`);
  expect(emailRes.status(), 'test/last-email missing — set CDAP_EMAIL_PROVIDER=memory').toBe(200);
  const { body_text } = await emailRes.json() as { body_text: string };
  const match = body_text.match(/token[=:]\s*([A-Za-z0-9_-]{20,})/i);
  expect(match, `token not found in: ${body_text.slice(0, 120)}`).toBeTruthy();
  const inviteToken = match![1];

  await apiRegisterAndVerify(ctx, inviteeEmail, inviteePassword);
  const login = await ctx.post(`${API_BASE}/auth/login`, {
    data: { email: inviteeEmail, password: inviteePassword },
  });
  const inviteeToken = (await login.json()).access_token;

  const accept = await ctx.post(`${API_BASE}/invitations/accept`, {
    headers: { authorization: `Bearer ${inviteeToken}` },
    data: { token: inviteToken },
  });
  expect(accept.status()).toBe(200);

  return inviteeToken;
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
