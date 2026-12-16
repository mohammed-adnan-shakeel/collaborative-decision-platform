import type { Role, SettingsResponse } from './types';

const ROLE_PERMISSIONS: Record<Role, string[]> = {
  owner: [
    'view_decisions', 'create_decision', 'edit_own_draft', 'submit_decision',
    'review_decision', 'comment', 'change_roles', 'remove_member',
    'verify_domain', 'manage_settings', 'manage_public_visibility',
    'transfer_ownership', 'suspend_org', 'delete_org',
  ],
  reviewer: [
    'view_decisions', 'create_decision', 'edit_own_draft',
    'submit_decision', 'review_decision', 'comment',
  ],
  member: [
    'view_decisions', 'create_decision', 'edit_own_draft',
    'submit_decision', 'comment',
  ],
  viewer: ['view_decisions'],
};

export type Permission =
  | 'view_decisions' | 'create_decision' | 'edit_own_draft' | 'submit_decision'
  | 'review_decision' | 'comment' | 'invite' | 'change_roles' | 'remove_member'
  | 'verify_domain' | 'manage_settings' | 'manage_public_visibility'
  | 'transfer_ownership' | 'suspend_org' | 'delete_org'
  | 'view_audit' | 'edit_others_draft';

export function can(role: Role | undefined, permission: Permission, settings?: SettingsResponse): boolean {
  if (!role) return false;
  if (permission === 'edit_others_draft') {
    return role === 'owner' && !!settings?.allow_owner_edit_others_draft;
  }
  if (permission === 'invite') {
    if (role === 'owner') return true;
    if (role === 'reviewer') return !!settings?.allow_reviewer_invites;
    return false;
  }
  if (permission === 'view_audit') {
    if (role === 'owner') return true;
    if (role === 'reviewer') return !!settings?.allow_reviewer_audit_view;
    return false;
  }
  return (ROLE_PERMISSIONS[role] || []).includes(permission);
}