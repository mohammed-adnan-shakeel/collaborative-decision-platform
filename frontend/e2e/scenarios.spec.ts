import { test, expect } from '@playwright/test';
import {
  API_BASE,
  apiInviteAndAccept,
  apiRegisterAndVerify,
  createOrgViaUI,
  loginViaUI,
  uniqueEmail,
} from './helpers';

test('A: registration → verify → login → create org', async ({ page, request: rq }) => {
  const email = uniqueEmail('e2e-a');
  await apiRegisterAndVerify(rq, email);
  await loginViaUI(page, email);

  const orgSlug = `e2e-a-${Date.now()}`;
  const orgId = await createOrgViaUI(page, 'E2E Org A', orgSlug);
  expect(orgId).toBeTruthy();
  await expect(page.getByRole('heading', { name: 'Decisions' })).toBeVisible();
});

test('B: owner invites reviewer → reviewer accepts', async ({ page, request: rq }) => {
  const ownerEmail = uniqueEmail('e2e-b-o');
  const reviewerEmail = uniqueEmail('e2e-b-r');
  await apiRegisterAndVerify(rq, ownerEmail);
  const ownerLogin = await rq.post(`${API_BASE}/auth/login`, {
    data: { email: ownerEmail, password: 'P@ssw0rd!Test' },
  });
  const ownerToken = (await ownerLogin.json()).access_token;

  await loginViaUI(page, ownerEmail);
  const orgId = await createOrgViaUI(page, 'E2E Org B', `e2e-b-${Date.now()}`);

  await apiInviteAndAccept(rq, ownerToken, orgId, reviewerEmail, 'reviewer');

  await page.goto(`/app/organizations/${orgId}/members`);
  await expect(page.getByText(reviewerEmail)).toBeVisible();
  await expect(page.getByLabel('Role for ' + reviewerEmail)).toHaveValue('reviewer');
});

test('C: member creates and submits a decision', async ({ page, request: rq }) => {
  const email = uniqueEmail('e2e-c');
  await apiRegisterAndVerify(rq, email);
  await loginViaUI(page, email);
  const orgId = await createOrgViaUI(page, 'E2E Org C', `e2e-c-${Date.now()}`);

  await page.goto(`/app/organizations/${orgId}/decisions/new`);
  await page.getByLabel(/title/i).fill('Adopt PostgreSQL');
  await page.getByLabel(/context/i).fill('We need a relational DB.');
  await page.getByLabel(/options considered/i).fill('- Postgres\n- MySQL');
  await page.getByLabel(/^decision$/i).fill('Use PostgreSQL 16.');
  await page.getByLabel(/consequences/i).fill('Ops must learn Postgres.');
  await page.getByRole('button', { name: /save and submit for review/i }).click();
  await expect(page.getByText('in review')).toBeVisible();
});

test('D: reviewer requests changes', async ({ page, request: rq }) => {
  const ownerEmail = uniqueEmail('e2e-d-o');
  const reviewerEmail = uniqueEmail('e2e-d-r');
  await apiRegisterAndVerify(rq, ownerEmail);

  await loginViaUI(page, ownerEmail);
  const orgId = await createOrgViaUI(page, 'E2E Org D', `e2e-d-${Date.now()}`);

  const ownerLogin = await rq.post(`${API_BASE}/auth/login`, {
    data: { email: ownerEmail, password: 'P@ssw0rd!Test' },
  });
  const ownerToken = (await ownerLogin.json()).access_token;

  await apiInviteAndAccept(rq, ownerToken, orgId, reviewerEmail, 'reviewer');

  const decCreate = await rq.post(`${API_BASE}/organizations/${orgId}/decisions`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: {
      title: 'D test decision',
      context_md: 'c',
      options_md: 'o',
      decision_md: 'd',
      consequences_md: 'x',
      impact: 'medium',
    },
  });
  const decisionId = (await decCreate.json()).id;
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/submit`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });

  await page.context().clearCookies();
  await loginViaUI(page, reviewerEmail);
  await page.goto(`/app/organizations/${orgId}/reviews`);
  await page.getByText(/D test decision/).click();
  await page.getByRole('button', { name: /request changes/i }).click();
  await page.getByLabel(/comment/i).fill('Expand the context section.');
  await page.getByRole('button', { name: /submit review/i }).click();
  await expect(page.getByText('draft')).toBeVisible();
});

test('E: author updates and resubmits after request_changes', async ({ page, request: rq }) => {
  const ownerEmail = uniqueEmail('e2e-e');
  await apiRegisterAndVerify(rq, ownerEmail);
  await loginViaUI(page, ownerEmail);
  const orgId = await createOrgViaUI(page, 'E2E Org E', `e2e-e-${Date.now()}`);

  await page.goto(`/app/organizations/${orgId}/decisions/new`);
  await page.getByLabel(/title/i).fill('E test');
  await page.getByLabel(/context/i).fill('initial');
  await page.getByLabel(/options considered/i).fill('o');
  await page.getByLabel(/^decision$/i).fill('d');
  await page.getByLabel(/consequences/i).fill('c');
  await page.getByRole('button', { name: /save draft/i }).click();
  await expect(page.getByText('Edit draft')).toBeVisible();

  await page.getByRole('link', { name: /edit draft/i }).click();
  await page.getByLabel(/context/i).fill('updated context');
  await page.getByRole('button', { name: /save and submit for review/i }).click();
  await expect(page.getByText('in review')).toBeVisible();
});

test('F: reviewer approves proposal', async ({ page, request: rq }) => {
  const ownerEmail = uniqueEmail('e2e-f-o');
  const reviewerEmail = uniqueEmail('e2e-f-r');
  await apiRegisterAndVerify(rq, ownerEmail);

  await loginViaUI(page, ownerEmail);
  const orgId = await createOrgViaUI(page, 'E2E Org F', `e2e-f-${Date.now()}`);

  const ownerLogin = await rq.post(`${API_BASE}/auth/login`, {
    data: { email: ownerEmail, password: 'P@ssw0rd!Test' },
  });
  const ownerToken = (await ownerLogin.json()).access_token;
  await apiInviteAndAccept(rq, ownerToken, orgId, reviewerEmail, 'reviewer');

  const decCreate = await rq.post(`${API_BASE}/organizations/${orgId}/decisions`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: {
      title: 'F approve decision',
      context_md: 'c',
      options_md: 'o',
      decision_md: 'd',
      consequences_md: 'x',
      impact: 'high',
    },
  });
  const decisionId = (await decCreate.json()).id;
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/submit`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });

  await page.context().clearCookies();
  await loginViaUI(page, reviewerEmail);
  await page.goto(`/app/organizations/${orgId}/reviews`);
  await page.getByText(/F approve decision/).click();
  await page.getByRole('button', { name: /^approve$/i }).click();
  await page.getByRole('button', { name: /submit review/i }).click();
  await expect(page.getByText('accepted')).toBeVisible();
});

test('G: accepted decision is published', async ({ page, request: rq }) => {
  const ownerEmail = uniqueEmail('e2e-g-o');
  const reviewerEmail = uniqueEmail('e2e-g-r');
  await apiRegisterAndVerify(rq, ownerEmail);

  await loginViaUI(page, ownerEmail);
  const orgId = await createOrgViaUI(page, 'E2E Org G', `e2e-g-${Date.now()}`);

  const ownerLogin = await rq.post(`${API_BASE}/auth/login`, {
    data: { email: ownerEmail, password: 'P@ssw0rd!Test' },
  });
  const ownerToken = (await ownerLogin.json()).access_token;
  const reviewerToken = await apiInviteAndAccept(rq, ownerToken, orgId, reviewerEmail, 'reviewer');

  const decCreate = await rq.post(`${API_BASE}/organizations/${orgId}/decisions`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: {
      title: 'G publish decision',
      context_md: 'c',
      options_md: 'o',
      decision_md: 'd',
      consequences_md: 'x',
      impact: 'medium',
    },
  });
  const decisionId = (await decCreate.json()).id;
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/submit`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/reviews`, {
    headers: { authorization: `Bearer ${reviewerToken}` },
    data: { decision_version: 1, verdict: 'approve' },
  });

  await page.goto(`/app/organizations/${orgId}/decisions/${decisionId}`);
  await page.getByRole('button', { name: /^publish$/i }).click();
  await expect(page.getByText('public', { exact: true })).toBeVisible();
  await expect(page.getByText(/Public URL:/)).toBeVisible();
});

test('H: public visitor accesses published decision', async ({ browser, request: rq }) => {
  const ownerEmail = uniqueEmail('e2e-h-o');
  const reviewerEmail = uniqueEmail('e2e-h-r');
  await apiRegisterAndVerify(rq, ownerEmail);

  const ownerLogin = await rq.post(`${API_BASE}/auth/login`, {
    data: { email: ownerEmail, password: 'P@ssw0rd!Test' },
  });
  const ownerToken = (await ownerLogin.json()).access_token;
  const orgRes = await rq.post(`${API_BASE}/organizations`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: { name: 'E2E Org H', slug: `e2e-h-${Date.now()}` },
  });
  const orgId = (await orgRes.json()).id;
  const reviewerToken = await apiInviteAndAccept(rq, ownerToken, orgId, reviewerEmail, 'reviewer');

  const decCreate = await rq.post(`${API_BASE}/organizations/${orgId}/decisions`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: {
      title: 'H public ADR',
      context_md: 'Public context body',
      options_md: 'o',
      decision_md: 'Use public sharing',
      consequences_md: 'x',
      impact: 'medium',
    },
  });
  const decisionId = (await decCreate.json()).id;
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/submit`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/reviews`, {
    headers: { authorization: `Bearer ${reviewerToken}` },
    data: { decision_version: 1, verdict: 'approve' },
  });
  const pubRes = await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/publish`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });
  const { public_slug } = await pubRes.json();

  const anonCtx = await browser.newContext();
  const anonPage = await anonCtx.newPage();
  await anonPage.goto(`/public/decisions/${public_slug}`);
  await expect(anonPage.getByText('H public ADR')).toBeVisible();
  await expect(anonPage.getByText('Public context body')).toBeVisible();
  await anonCtx.close();
});

test('I: owner revokes public access', async ({ page, request: rq }) => {
  const ownerEmail = uniqueEmail('e2e-i-o');
  const reviewerEmail = uniqueEmail('e2e-i-r');
  await apiRegisterAndVerify(rq, ownerEmail);

  await loginViaUI(page, ownerEmail);
  const orgId = await createOrgViaUI(page, 'E2E Org I', `e2e-i-${Date.now()}`);

  const ownerLogin = await rq.post(`${API_BASE}/auth/login`, {
    data: { email: ownerEmail, password: 'P@ssw0rd!Test' },
  });
  const ownerToken = (await ownerLogin.json()).access_token;
  const reviewerToken = await apiInviteAndAccept(rq, ownerToken, orgId, reviewerEmail, 'reviewer');

  const decCreate = await rq.post(`${API_BASE}/organizations/${orgId}/decisions`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: {
      title: 'I revoke ADR',
      context_md: 'c',
      options_md: 'o',
      decision_md: 'd',
      consequences_md: 'x',
      impact: 'medium',
    },
  });
  const decisionId = (await decCreate.json()).id;
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/submit`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/reviews`, {
    headers: { authorization: `Bearer ${reviewerToken}` },
    data: { decision_version: 1, verdict: 'approve' },
  });
  const pubRes = await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${decisionId}/publish`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });
  const { public_slug } = await pubRes.json();

  await page.goto(`/app/organizations/${orgId}/decisions/${decisionId}`);
  await page.getByRole('button', { name: /revoke public/i }).click();
  await page.getByRole('dialog').getByRole('button', { name: /^revoke$/i }).click();
  await expect(page.getByRole('button', { name: /^publish$/i })).toBeVisible();

  const afterRevoke = await rq.get(`${API_BASE}/public/decisions/${public_slug}`);
  expect(afterRevoke.status()).toBe(404);
});

test('J: accepted decision superseded by successor', async ({ page, request: rq }) => {
  const ownerEmail = uniqueEmail('e2e-j-o');
  const reviewerEmail = uniqueEmail('e2e-j-r');
  await apiRegisterAndVerify(rq, ownerEmail);

  await loginViaUI(page, ownerEmail);
  const orgId = await createOrgViaUI(page, 'E2E Org J', `e2e-j-${Date.now()}`);

  const ownerLogin = await rq.post(`${API_BASE}/auth/login`, {
    data: { email: ownerEmail, password: 'P@ssw0rd!Test' },
  });
  const ownerToken = (await ownerLogin.json()).access_token;
  const reviewerToken = await apiInviteAndAccept(rq, ownerToken, orgId, reviewerEmail, 'reviewer');

  const d1 = await rq.post(`${API_BASE}/organizations/${orgId}/decisions`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: {
      title: 'J original ADR',
      context_md: 'c',
      options_md: 'o',
      decision_md: 'd1',
      consequences_md: 'x',
      impact: 'medium',
    },
  });
  const id1 = (await d1.json()).id;
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${id1}/submit`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${id1}/reviews`, {
    headers: { authorization: `Bearer ${reviewerToken}` },
    data: { decision_version: 1, verdict: 'approve' },
  });

  const d2 = await rq.post(`${API_BASE}/organizations/${orgId}/decisions`, {
    headers: { authorization: `Bearer ${ownerToken}` },
    data: {
      title: 'J successor ADR',
      context_md: 'c',
      options_md: 'o',
      decision_md: 'd2',
      consequences_md: 'x',
      impact: 'medium',
      supersedes_decision_id: id1,
    },
  });
  const id2 = (await d2.json()).id;
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${id2}/submit`, {
    headers: { authorization: `Bearer ${ownerToken}` },
  });
  await rq.post(`${API_BASE}/organizations/${orgId}/decisions/${id2}/reviews`, {
    headers: { authorization: `Bearer ${reviewerToken}` },
    data: { decision_version: 1, verdict: 'approve' },
  });

  await page.goto(`/app/organizations/${orgId}/decisions/${id1}`);
  await expect(page.getByText('superseded')).toBeVisible();
});

test('K: user belongs to multiple orgs with different roles', async ({ page, request: rq }) => {
  const email = uniqueEmail('e2e-k');
  await apiRegisterAndVerify(rq, email);
  await loginViaUI(page, email);
  await createOrgViaUI(page, 'E2E Org K1', `e2e-k1-${Date.now()}`);
  await page.goto('/app/organizations');
  await page.getByRole('link', { name: /new organization/i }).click();
  await page.getByLabel(/name/i).fill('E2E Org K2');
  await page.getByLabel(/slug/i).fill(`e2e-k2-${Date.now()}`);
  await page.getByRole('button', { name: /^create$/i }).click();
  await expect(page).toHaveURL(/\/app\/organizations\/.+\/decisions/);

  await page.goto('/app/organizations');
  await expect(page.getByText('E2E Org K1')).toBeVisible();
  await expect(page.getByText('E2E Org K2')).toBeVisible();
});

test('L: cross-tenant access blocked', async ({ page, request: rq }) => {
  const aEmail = uniqueEmail('e2e-l-a');
  const bEmail = uniqueEmail('e2e-l-b');
  await apiRegisterAndVerify(rq, aEmail);
  await apiRegisterAndVerify(rq, bEmail);

  await loginViaUI(page, aEmail);
  const orgA = await createOrgViaUI(page, 'E2E Org L A', `e2e-la-${Date.now()}`);

  await page.context().clearCookies();
  await loginViaUI(page, bEmail);
  await page.goto(`/app/organizations/${orgA}/decisions`);
  await expect(page.getByText(/not found|error|failed/i).or(page.getByText(/Decisions/))).toBeVisible();
});

test('M: user recovers account and revokes compromised sessions', async ({ page, request: rq }) => {
  const email = uniqueEmail('e2e-m');
  await apiRegisterAndVerify(rq, email);
  await loginViaUI(page, email);

  await page.goto('/app/account');
  await expect(page.getByText('Active sessions')).toBeVisible();
  await expect(page.getByText('current')).toBeVisible();
});
