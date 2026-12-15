import pytest

from app.core.permissions import Permission, Role, can, can_invite_role


class FakeSettings:
    allow_reviewer_invites = False
    allow_owner_edit_others_draft = False
    allow_reviewer_audit_view = False


class FakeSettingsOn:
    allow_reviewer_invites = True
    allow_owner_edit_others_draft = True
    allow_reviewer_audit_view = True


def test_viewer_read_only():
    s = FakeSettings()
    assert can(Role.VIEWER, Permission.VIEW_DECISIONS, s) is True
    for p in [Permission.CREATE_DECISION, Permission.COMMENT, Permission.INVITE_MEMBER,
              Permission.MANAGE_SETTINGS, Permission.CHANGE_ROLES]:
        assert can(Role.VIEWER, p, s) is False


def test_member_can_create_not_review():
    s = FakeSettings()
    assert can(Role.MEMBER, Permission.CREATE_DECISION, s) is True
    assert can(Role.MEMBER, Permission.REVIEW_DECISION, s) is False
    assert can(Role.MEMBER, Permission.INVITE_MEMBER, s) is False


def test_reviewer_policy_gated():
    assert can(Role.REVIEWER, Permission.REVIEW_DECISION, FakeSettings()) is True
    assert can(Role.REVIEWER, Permission.INVITE_MEMBER, FakeSettings()) is False
    assert can(Role.REVIEWER, Permission.INVITE_MEMBER, FakeSettingsOn()) is True
    assert can(Role.REVIEWER, Permission.VIEW_AUDIT, FakeSettings()) is False
    assert can(Role.REVIEWER, Permission.VIEW_AUDIT, FakeSettingsOn()) is True


def test_owner_policies():
    assert can(Role.OWNER, Permission.EDIT_OTHERS_DRAFT, FakeSettings()) is False
    assert can(Role.OWNER, Permission.EDIT_OTHERS_DRAFT, FakeSettingsOn()) is True
    assert can(Role.OWNER, Permission.MANAGE_SETTINGS, FakeSettings()) is True


def test_invite_authority():
    assert can_invite_role(Role.OWNER, Role.MEMBER) is True
    assert can_invite_role(Role.OWNER, Role.REVIEWER) is True
    assert can_invite_role(Role.OWNER, Role.OWNER) is False
    assert can_invite_role(Role.REVIEWER, Role.MEMBER) is True
    assert can_invite_role(Role.REVIEWER, Role.VIEWER) is True
    assert can_invite_role(Role.REVIEWER, Role.REVIEWER) is False
    assert can_invite_role(Role.REVIEWER, Role.OWNER) is False
    assert can_invite_role(Role.MEMBER, Role.VIEWER) is False