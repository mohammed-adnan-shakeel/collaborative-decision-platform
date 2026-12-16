import { describe, it, expect } from 'vitest';
import { can } from '../lib/permissions';
import type { SettingsResponse } from '../lib/types';

const base: SettingsResponse = {
  allow_reviewer_invites: false,
  allow_owner_edit_others_draft: false,
  allow_reviewer_audit_view: false,
  auto_join_enabled: false,
  auto_join_role: 'member',
  quota_overrides: {},
};

describe('permissions', () => {
  it('viewer is read-only', () => {
    expect(can('viewer', 'view_decisions', base)).toBe(true);
    expect(can('viewer', 'create_decision', base)).toBe(false);
    expect(can('viewer', 'comment', base)).toBe(false);
  });

  it('member can create but not review', () => {
    expect(can('member', 'create_decision', base)).toBe(true);
    expect(can('member', 'review_decision', base)).toBe(false);
  });

  it('reviewer policy-gated for invites', () => {
    expect(can('reviewer', 'invite', base)).toBe(false);
    expect(can('reviewer', 'invite', { ...base, allow_reviewer_invites: true })).toBe(true);
  });

  it('owner can always view audit, reviewer only when gated', () => {
    expect(can('owner', 'view_audit', base)).toBe(true);
    expect(can('reviewer', 'view_audit', base)).toBe(false);
    expect(can('reviewer', 'view_audit', { ...base, allow_reviewer_audit_view: true })).toBe(true);
  });

  it('edit_others_draft gated on owner + setting', () => {
    expect(can('owner', 'edit_others_draft', base)).toBe(false);
    expect(can('owner', 'edit_others_draft', { ...base, allow_owner_edit_others_draft: true })).toBe(true);
    expect(can('reviewer', 'edit_others_draft', { ...base, allow_owner_edit_others_draft: true })).toBe(false);
  });
});