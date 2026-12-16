import { describe, it, expect, vi, beforeEach } from 'vitest';
import { api, ApiError } from '../lib/api';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status, headers: { 'content-type': 'application/json' },
  });
}

describe('api client', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('unwraps successful JSON response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ status: 'ok' })));
    const res = await api.public.getDecision('abc');
    expect(res).toEqual({ status: 'ok' });
  });

  it('throws ApiError on 4xx', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      jsonResponse({ error: { code: 'not_found', message: 'Not found' } }, 404),
    ));
    await expect(api.public.getDecision('missing')).rejects.toBeInstanceOf(ApiError);
  });

  it('auto-refreshes on 401 and retries', async () => {
    const fetchMock = vi.fn()
      // First call: /me → 401
      .mockResolvedValueOnce(jsonResponse({ error: { code: 'unauthenticated', message: 'no' } }, 401))
      // Second call: /auth/refresh → success
      .mockResolvedValueOnce(jsonResponse({ access_token: 'fresh', token_type: 'bearer', expires_in: 900, user_id: 'u1' }))
      // Third call: retry /me → success
      .mockResolvedValueOnce(jsonResponse({ id: 'u1', email: 'a@b.c', full_name: 'A', is_email_verified: true, status: 'active', created_at: '' }));
    vi.stubGlobal('fetch', fetchMock);

    const user = await api.auth.me();
    expect(user.id).toBe('u1');
    expect(fetchMock).toHaveBeenCalledTimes(3);
    // Confirm refresh URL was called
    expect(fetchMock.mock.calls[1][0]).toContain('/auth/refresh');
  });

  it('clears token and notifies on refresh failure', async () => {
    const onFail = vi.fn();
    api.onAuthFailure(onFail);
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(jsonResponse({ error: { code: 'unauthenticated', message: 'no' } }, 401))
      .mockResolvedValueOnce(new Response('', { status: 401 }));
    vi.stubGlobal('fetch', fetchMock);
    await expect(api.auth.me()).rejects.toBeInstanceOf(ApiError);
    expect(onFail).toHaveBeenCalled();
  });
});