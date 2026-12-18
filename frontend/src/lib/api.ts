import type {
  AuthMethodListResponse, AuditLogListResponse, AutoJoinScanResponse,
  CommentInfo, CommentListResponse, DecisionInfo, DecisionListResponse,
  DecisionVersionInfo, DecisionVersionListResponse,
  DomainChallengeResponse, DomainListResponse, DomainVerificationInfo,
  InvitationAcceptedResponse, InvitationInfo, InvitationListResponse,
  InvitationPreviewResponse, MemberListResponse,
  MessageResponse, OrganizationListResponse, OrganizationResponse,
  PendingTransferListResponse, PublishResponse, PublicDecisionInfo,
  RefreshResponse, ReviewListResponse, ReviewQueueResponse,
  ReviewSubmitResponse, SearchResponse, SessionListResponse,
  SettingsResponse, UserResponse, UUID, Verdict,
} from './types';

const BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
  ) { super(message); }
}

class ApiClient {
  private accessToken: string | null = null;
  private authFailureHandlers: Array<() => void> = [];
  private refreshPromise: Promise<boolean> | null = null;

  setAccessToken(token: string | null): void { this.accessToken = token; }
  onAuthFailure(cb: () => void): void { this.authFailureHandlers.push(cb); }

  private getCsrfToken(): string | null {
    const m = document.cookie.match(/(?:^|;\s*)cdap_csrf=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : null;
  }

  /** Explicit refresh (used at bootstrap). Returns true on success. */
  async refresh(): Promise<boolean> {
    if (this.refreshPromise) return this.refreshPromise;
    this.refreshPromise = (async () => {
      try {
        const csrf = this.getCsrfToken();
        const res = await fetch(`${BASE}/auth/refresh`, {
          method: 'POST',
          credentials: 'include',
          headers: csrf ? { 'x-csrf-token': csrf } : {},
        });
        if (!res.ok) return false;
        const data: RefreshResponse = await res.json();
        this.accessToken = data.access_token;
        return true;
      } catch { return false; }
      finally { this.refreshPromise = null; }
    })();
    return this.refreshPromise;
  }

  private async request<T>(
    path: string,
    opts: RequestInit & { auth?: boolean; csrf?: boolean; _retried?: boolean } = {},
  ): Promise<T> {
    const headers = new Headers(opts.headers);
    if (opts.body && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }
    if (opts.auth !== false && this.accessToken) {
      headers.set('Authorization', `Bearer ${this.accessToken}`);
    }
    if (opts.csrf) {
      const csrf = this.getCsrfToken();
      if (csrf) headers.set('x-csrf-token', csrf);
    }

    const res = await fetch(`${BASE}${path}`, { ...opts, headers, credentials: 'include' });

    if (res.status === 401 && opts.auth !== false && !opts._retried) {
      const refreshed = await this.refresh();
      if (refreshed) return this.request<T>(path, { ...opts, _retried: true });
      this.accessToken = null;
      this.authFailureHandlers.forEach((h) => h());
      throw new ApiError(401, 'unauthenticated', 'Session expired');
    }

    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      const err = (body as { error?: { code?: string; message?: string; details?: unknown } }).error
        || { code: 'unknown', message: res.statusText };
      throw new ApiError(res.status, err.code || 'unknown', err.message || res.statusText, err.details);
    }

    if (res.status === 204) return undefined as T;
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) return res.json() as Promise<T>;
    return (await res.text()) as unknown as T;
  }

  // ---------- Auth ----------
  auth = {
    register: (data: { email: string; full_name: string; password: string; turnstile_token?: string }) =>
      this.request<MessageResponse>('/auth/register', { method: 'POST', body: JSON.stringify(data), auth: false }),
    verifyEmail: (data: { email: string; otp: string }) =>
      this.request<MessageResponse>('/auth/verify-email', { method: 'POST', body: JSON.stringify(data), auth: false }),
    resendVerification: (email: string) =>
      this.request<MessageResponse>('/auth/resend-verification', { method: 'POST', body: JSON.stringify({ email }), auth: false }),
    login: async (email: string, password: string, turnstile_token?: string) => {
      const data = await this.request<RefreshResponse>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password, turnstile_token }),
        auth: false,
      });
      this.accessToken = data.access_token;
      return data;
    },
    logout: async () => {
      await this.request<MessageResponse>('/auth/logout', { method: 'POST', csrf: true });
      this.accessToken = null;
    },
    forgotPassword: (email: string) =>
      this.request<MessageResponse>('/auth/password/forgot', { method: 'POST', body: JSON.stringify({ email }), auth: false }),
    resetPassword: (token: string, new_password: string) =>
      this.request<MessageResponse>('/auth/password/reset', {
        method: 'POST', body: JSON.stringify({ token, new_password }), auth: false,
      }),
    me: () => this.request<UserResponse>('/auth/me'),
    listSessions: () => this.request<SessionListResponse>('/auth/me/sessions'),
    revokeSession: (id: UUID) =>
      this.request<MessageResponse>(`/auth/me/sessions/${id}`, { method: 'DELETE' }),
    revokeAllOtherSessions: () =>
      this.request<MessageResponse>('/auth/me/sessions', { method: 'DELETE' }),
    listAuthMethods: () => this.request<AuthMethodListResponse>('/auth/me/auth-methods'),
    removeAuthMethod: (provider: string) =>
      this.request<MessageResponse>(`/auth/me/auth-methods/${provider}`, { method: 'DELETE' }),
    googleStartUrl: (mode: 'login' | 'link' = 'login') =>
      `${BASE}/auth/google/start?mode=${mode}`,
    googleLinkStart: async (): Promise<void> => {
      const data = await this.request<{ authorization_url: string }>(
        '/auth/google/start?mode=link&format=json',
      );
      window.location.assign(data.authorization_url);
    },
  };

  // ---------- Orgs ----------
  orgs = {
    list: () => this.request<OrganizationListResponse>('/organizations'),
    create: (data: { name: string; slug: string }) =>
      this.request<OrganizationResponse>('/organizations', { method: 'POST', body: JSON.stringify(data) }),
    get: (id: UUID) => this.request<OrganizationResponse>(`/organizations/${id}`),
    update: (id: UUID, data: { name?: string }) =>
      this.request<OrganizationResponse>(`/organizations/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
    suspend: (id: UUID) =>
      this.request<MessageResponse>(`/organizations/${id}/suspend`, { method: 'POST' }),
    restore: (id: UUID) =>
      this.request<MessageResponse>(`/organizations/${id}/restore`, { method: 'POST' }),
    requestDelete: (id: UUID) =>
      this.request<MessageResponse>(`/organizations/${id}`, { method: 'DELETE' }),
    cancelDelete: (id: UUID) =>
      this.request<MessageResponse>(`/organizations/${id}/deletion/cancel`, { method: 'POST' }),
    getSettings: (id: UUID) => this.request<SettingsResponse>(`/organizations/${id}/settings`),
    updateSettings: (id: UUID, data: Partial<{
      allow_reviewer_invites: boolean;
      allow_owner_edit_others_draft: boolean;
      allow_reviewer_audit_view: boolean;
      auto_join_enabled: boolean;
      auto_join_role: string;
    }>) => this.request<SettingsResponse>(`/organizations/${id}/settings`, { method: 'PATCH', body: JSON.stringify(data) }),
    initiateTransfer: (id: UUID, to_user_id: UUID, new_role_for_me: string) =>
      this.request<MessageResponse>(`/organizations/${id}/ownership-transfer`, {
        method: 'POST', body: JSON.stringify({ to_user_id, new_role_for_me }),
      }),
    acceptTransfer: (id: UUID) =>
      this.request<MessageResponse>(`/organizations/${id}/ownership-transfer/accept`, { method: 'POST' }),
    declineTransfer: (id: UUID) =>
      this.request<MessageResponse>(`/organizations/${id}/ownership-transfer/decline`, { method: 'POST' }),
    cancelTransfer: (id: UUID) =>
      this.request<MessageResponse>(`/organizations/${id}/ownership-transfer`, { method: 'DELETE' }),
    pendingTransfers: () => this.request<PendingTransferListResponse>('/organizations/me/pending-transfers'),
  };

  // ---------- Members ----------
  members = {
    list: (orgId: UUID) =>
      this.request<MemberListResponse>(`/organizations/${orgId}/members`),
    changeRole: (orgId: UUID, userId: UUID, role: string) =>
      this.request<MessageResponse>(`/organizations/${orgId}/members/${userId}`, {
        method: 'PATCH', body: JSON.stringify({ role }),
      }),
    remove: (orgId: UUID, userId: UUID) =>
      this.request<MessageResponse>(`/organizations/${orgId}/members/${userId}`, { method: 'DELETE' }),
  };

  // ---------- Invitations ----------
  invitations = {
    create: (orgId: UUID, data: { email: string; role: string; max_uses?: number; expires_in_hours?: number }) =>
      this.request<InvitationInfo>(`/organizations/${orgId}/invitations`, {
        method: 'POST', body: JSON.stringify({ max_uses: 1, expires_in_hours: 72, ...data }),
      }),
    list: (orgId: UUID) =>
      this.request<InvitationListResponse>(`/organizations/${orgId}/invitations`),
    revoke: (orgId: UUID, id: UUID) =>
      this.request<MessageResponse>(`/organizations/${orgId}/invitations/${id}`, { method: 'DELETE' }),
    preview: (token: string) =>
      this.request<InvitationPreviewResponse>(`/invitations/${token}/preview`),
    accept: (token: string) =>
      this.request<InvitationAcceptedResponse>('/invitations/accept', {
        method: 'POST', body: JSON.stringify({ token }),
      }),
  };

  // ---------- Domains ----------
  domains = {
    list: (orgId: UUID) =>
      this.request<DomainListResponse>(`/organizations/${orgId}/domains`),
    create: (orgId: UUID, domain: string) =>
      this.request<DomainChallengeResponse>(`/organizations/${orgId}/domains`, {
        method: 'POST', body: JSON.stringify({ domain }),
      }),
    verify: (orgId: UUID, challengeId: UUID) =>
      this.request<DomainVerificationInfo>(`/organizations/${orgId}/domains/${challengeId}/verify`, { method: 'POST' }),
    remove: (orgId: UUID, challengeId: UUID) =>
      this.request<MessageResponse>(`/organizations/${orgId}/domains/${challengeId}`, { method: 'DELETE' }),
    scanAutojoin: () =>
      this.request<AutoJoinScanResponse>('/me/autojoin/scan', { method: 'POST' }),
  };

  // ---------- Decisions ----------
  decisions = {
    list: (orgId: UUID, params: {
      status?: string; impact?: string; tag?: string; author_id?: UUID;
      sort?: string; limit?: number; offset?: number;
    } = {}) => {
      const q = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== '') q.set(k, String(v)); });
      const qs = q.toString();
      return this.request<DecisionListResponse>(`/organizations/${orgId}/decisions${qs ? `?${qs}` : ''}`);
    },
    create: (orgId: UUID, data: Partial<DecisionInfo> & { title: string }) =>
      this.request<DecisionInfo>(`/organizations/${orgId}/decisions`, {
        method: 'POST', body: JSON.stringify(data),
      }),
    get: (orgId: UUID, id: UUID) =>
      this.request<DecisionInfo>(`/organizations/${orgId}/decisions/${id}`),
    update: (orgId: UUID, id: UUID, expected_version: number, data: Partial<DecisionInfo>) =>
      this.request<DecisionInfo>(`/organizations/${orgId}/decisions/${id}`, {
        method: 'PATCH', body: JSON.stringify({ expected_version, ...data }),
      }),
    delete: (orgId: UUID, id: UUID) =>
      this.request<MessageResponse>(`/organizations/${orgId}/decisions/${id}`, { method: 'DELETE' }),
    submit: (orgId: UUID, id: UUID) =>
      this.request<DecisionInfo>(`/organizations/${orgId}/decisions/${id}/submit`, { method: 'POST' }),
    listVersions: (orgId: UUID, id: UUID) =>
      this.request<DecisionVersionListResponse>(`/organizations/${orgId}/decisions/${id}/versions`),
    getVersion: (orgId: UUID, id: UUID, n: number) =>
      this.request<DecisionVersionInfo>(`/organizations/${orgId}/decisions/${id}/versions/${n}`),
    publish: (orgId: UUID, id: UUID) =>
      this.request<PublishResponse>(`/organizations/${orgId}/decisions/${id}/publish`, { method: 'POST' }),
    revokePublic: (orgId: UUID, id: UUID) =>
      this.request<PublishResponse>(`/organizations/${orgId}/decisions/${id}/publish`, { method: 'DELETE' }),
    exportUrl: (orgId: UUID, id: UUID, format: 'markdown' | 'json') =>
      `${BASE}/organizations/${orgId}/decisions/${id}/export?format=${format}`,
    exportFetch: async (orgId: UUID, id: UUID, format: 'markdown' | 'json'): Promise<string> => {
      const res = await fetch(`${BASE}/organizations/${orgId}/decisions/${id}/export?format=${format}`, {
        headers: this.accessToken ? { Authorization: `Bearer ${this.accessToken}` } : {},
        credentials: 'include',
      });
      if (!res.ok) throw new ApiError(res.status, 'export_failed', 'Export failed');
      return res.text();
    },
  };

  // ---------- Reviews ----------
  reviews = {
    submit: (orgId: UUID, decisionId: UUID, data: { decision_version: number; verdict: Verdict; comment?: string }) =>
      this.request<ReviewSubmitResponse>(`/organizations/${orgId}/decisions/${decisionId}/reviews`, {
        method: 'POST', body: JSON.stringify(data),
      }),
    listForDecision: (orgId: UUID, decisionId: UUID) =>
      this.request<ReviewListResponse>(`/organizations/${orgId}/decisions/${decisionId}/reviews`),
    mine: (orgId: UUID) =>
      this.request<ReviewListResponse>(`/organizations/${orgId}/reviews/mine`),
    queue: (orgId: UUID) =>
      this.request<ReviewQueueResponse>(`/organizations/${orgId}/reviews/queue`),
  };

  // ---------- Audit ----------
  audit = {
    list: (orgId: UUID, params: {
      entity_type?: string; entity_id?: UUID; action?: string; actor_id?: UUID;
      limit?: number; offset?: number;
    } = {}) => {
      const q = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== '') q.set(k, String(v)); });
      const qs = q.toString();
      return this.request<AuditLogListResponse>(`/organizations/${orgId}/audit${qs ? `?${qs}` : ''}`);
    },
  };

  // ---------- Comments ----------
  comments = {
    list: (orgId: UUID, decisionId: UUID) =>
      this.request<CommentListResponse>(`/organizations/${orgId}/decisions/${decisionId}/comments`),
    create: (orgId: UUID, decisionId: UUID, body: string, parent_comment_id?: UUID) =>
      this.request<CommentInfo>(`/organizations/${orgId}/decisions/${decisionId}/comments`, {
        method: 'POST', body: JSON.stringify({ body, parent_comment_id }),
      }),
    update: (orgId: UUID, decisionId: UUID, commentId: UUID, body: string) =>
      this.request<CommentInfo>(`/organizations/${orgId}/decisions/${decisionId}/comments/${commentId}`, {
        method: 'PATCH', body: JSON.stringify({ body }),
      }),
    delete: (orgId: UUID, decisionId: UUID, commentId: UUID) =>
      this.request<MessageResponse>(`/organizations/${orgId}/decisions/${decisionId}/comments/${commentId}`, { method: 'DELETE' }),
  };

  // ---------- Search ----------
  search = (orgId: UUID, q: string, params: {
    status?: string; impact?: string; tag?: string; author_id?: UUID;
    sort?: string; limit?: number; offset?: number;
  } = {}) => {
    const qs = new URLSearchParams({ q, ...Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== '').map(([k, v]) => [k, String(v)])) });
    return this.request<SearchResponse>(`/organizations/${orgId}/search?${qs}`);
  };

  // ---------- Public ----------
  public = {
    getDecision: (slug: string) => this.request<PublicDecisionInfo>(`/public/decisions/${slug}`, { auth: false }),
  };
}

export const api = new ApiClient();