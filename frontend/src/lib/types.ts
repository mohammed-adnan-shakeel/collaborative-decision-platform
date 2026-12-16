export type UUID = string;

export interface MessageResponse { message: string; }

// Auth
export interface UserResponse {
  id: UUID; email: string; full_name: string;
  is_email_verified: boolean; status: string; created_at: string;
}
export interface SessionInfo {
  id: UUID; user_agent: string | null; created_at: string;
  last_used_at: string | null; expires_at: string; is_current: boolean;
}
export interface SessionListResponse { sessions: SessionInfo[]; }
export interface AuthMethodInfo { provider: string; created_at: string | null; }
export interface AuthMethodListResponse { methods: AuthMethodInfo[]; }
export interface RefreshResponse {
  access_token: string; token_type: string; expires_in: number; user_id: string;
}

// Orgs
export interface OrganizationResponse {
  id: UUID; name: string; slug: string; status: string;
  verified_domain: string | null; is_verified_org: boolean;
  plan_tier: string; my_role: Role; created_at: string;
}
export interface OrganizationListResponse { organizations: OrganizationResponse[]; }
export interface SettingsResponse {
  allow_reviewer_invites: boolean;
  allow_owner_edit_others_draft: boolean;
  allow_reviewer_audit_view: boolean;
  auto_join_enabled: boolean;
  auto_join_role: string;
  quota_overrides: Record<string, number>;
}
export interface PendingTransferInfo {
  organization_id: UUID; organization_name: string; organization_slug: string;
  from_user_id: UUID; from_user_email: string; from_user_full_name: string;
  expires_at: string;
}
export interface PendingTransferListResponse { transfers: PendingTransferInfo[]; }

// Members
export interface MemberInfo {
  user_id: UUID; email: string; full_name: string;
  role: Role; status: string; joined_at: string;
}
export interface MemberListResponse { members: MemberInfo[]; }

// Invitations
export interface InvitationInfo {
  id: UUID; email: string; role: Role; expires_at: string;
  max_uses: number; used_count: number;
  revoked_at: string | null; created_at: string;
}
export interface InvitationListResponse { invitations: InvitationInfo[]; }
export interface InvitationPreviewResponse {
  organization_name: string; organization_slug: string; role: Role; expires_at: string;
}
export interface InvitationAcceptedResponse { organization_id: UUID; role: Role; }

// Domains
export interface DomainChallengeResponse {
  id: UUID; domain: string; record_type: string;
  record_name: string; record_value: string; expires_at: string;
}
export interface DomainVerificationInfo {
  id: UUID; domain: string; status: string;
  expires_at: string; verified_at: string | null;
}
export interface DomainListResponse { domains: DomainVerificationInfo[]; }
export interface AutoJoinScanResponse { joined_organization_ids: UUID[]; }

// Decisions
export type Role = 'owner' | 'reviewer' | 'member' | 'viewer';
export type Impact = 'low' | 'medium' | 'high' | 'critical';
export type DecisionStatus = 'draft' | 'in_review' | 'accepted' | 'rejected' | 'superseded';

export interface DecisionInfo {
  id: UUID; organization_id: UUID; sequence_num: number;
  title: string; status: DecisionStatus; impact: Impact;
  context_md: string; options_md: string;
  decision_md: string; consequences_md: string;
  author_id: UUID; current_version: number; version_lock: number;
  is_public: boolean; public_slug: string | null;
  supersedes_decision_id: UUID | null;
  superseded_by_id: UUID | null;
  rejection_reason: string | null;
  tags: string[];
  created_at: string; updated_at: string;
  submitted_at: string | null; accepted_at: string | null;
  rejected_at: string | null; superseded_at: string | null;
}
export interface DecisionListResponse {
  decisions: DecisionInfo[]; total: number; limit: number; offset: number;
}
export interface DecisionVersionInfo {
  id: UUID; version_number: number;
  content_snapshot: Record<string, unknown>;
  content_hash: string; created_by: UUID | null;
  change_reason: string; created_at: string;
}
export interface DecisionVersionListResponse { versions: DecisionVersionInfo[]; }

// Reviews
export type Verdict = 'approve' | 'reject' | 'request_changes';
export interface ReviewInfo {
  id: UUID; decision_id: UUID; decision_version: number;
  reviewer_id: UUID; verdict: Verdict;
  comment: string | null; created_at: string;
}
export interface ReviewSubmitResponse { review: ReviewInfo; decision: DecisionInfo; }
export interface ReviewListResponse { reviews: ReviewInfo[]; }
export interface ReviewQueueItem {
  decision: DecisionInfo; my_verdict_on_current_version: Verdict | null;
}
export interface ReviewQueueResponse { decisions: ReviewQueueItem[]; total: number; }

// Audit
export interface AuditLogInfo {
  id: UUID; organization_id: UUID | null; actor_id: UUID | null;
  entity_type: string; entity_id: UUID | null;
  action: string;
  before_json: Record<string, unknown> | null;
  after_json: Record<string, unknown> | null;
  correlation_id: string | null; ip_hash: string | null;
  created_at: string;
}
export interface AuditLogListResponse {
  entries: AuditLogInfo[]; total: number; limit: number; offset: number;
}

// Comments
export interface CommentAuthorInfo { id: UUID; full_name: string; }
export interface CommentInfo {
  id: UUID; decision_id: UUID;
  parent_comment_id: UUID | null;
  author: CommentAuthorInfo;
  body: string | null;
  is_deleted: boolean;
  created_at: string; updated_at: string;
  deleted_at: string | null;
}
export interface CommentListResponse { comments: CommentInfo[]; }

// Search
export interface SearchResponse {
  query: string; decisions: DecisionInfo[];
  total: number; limit: number; offset: number;
}

// Public
export interface PublicDecisionInfo {
  public_slug: string; sequence_num: number;
  title: string; status: DecisionStatus; impact: Impact;
  context_md: string; options_md: string;
  decision_md: string; consequences_md: string;
  tags: string[];
  accepted_at: string | null; superseded_at: string | null;
  superseded_by_public_slug: string | null;
  organization: { name: string };
  author: { full_name: string };
}
export interface PublishResponse { public_slug: string | null; is_public: boolean; }