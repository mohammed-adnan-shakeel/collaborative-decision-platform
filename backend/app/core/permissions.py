from enum import Enum


class Role(str, Enum):
    OWNER = "owner"
    REVIEWER = "reviewer"
    MEMBER = "member"
    VIEWER = "viewer"


class Permission(str, Enum):
    VIEW_DECISIONS = "view_decisions"
    CREATE_DECISION = "create_decision"
    EDIT_OWN_DRAFT = "edit_own_draft"
    EDIT_OTHERS_DRAFT = "edit_others_draft"   # policy-gated
    SUBMIT_DECISION = "submit_decision"
    REVIEW_DECISION = "review_decision"       # approve / reject / request changes
    COMMENT = "comment"
    INVITE_MEMBER = "invite_member"           # policy-gated for reviewer
    CHANGE_ROLES = "change_roles"
    REMOVE_MEMBER = "remove_member"
    VERIFY_DOMAIN = "verify_domain"
    MANAGE_SETTINGS = "manage_settings"
    MANAGE_PUBLIC_VISIBILITY = "manage_public_visibility"
    VIEW_AUDIT = "view_audit"                 # policy-gated for reviewer
    TRANSFER_OWNERSHIP = "transfer_ownership"
    SUSPEND_ORG = "suspend_org"
    DELETE_ORG = "delete_org"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset({
        Permission.VIEW_DECISIONS, Permission.CREATE_DECISION, Permission.EDIT_OWN_DRAFT,
        Permission.SUBMIT_DECISION, Permission.REVIEW_DECISION, Permission.COMMENT,
        Permission.CHANGE_ROLES, Permission.REMOVE_MEMBER, Permission.VERIFY_DOMAIN,
        Permission.MANAGE_SETTINGS, Permission.MANAGE_PUBLIC_VISIBILITY,
        Permission.TRANSFER_OWNERSHIP, Permission.SUSPEND_ORG, Permission.DELETE_ORG,
        Permission.INVITE_MEMBER, Permission.VIEW_AUDIT,
        Permission.EDIT_OTHERS_DRAFT,
    }),
    Role.REVIEWER: frozenset({
        Permission.VIEW_DECISIONS, Permission.CREATE_DECISION, Permission.EDIT_OWN_DRAFT,
        Permission.SUBMIT_DECISION, Permission.REVIEW_DECISION, Permission.COMMENT,
    }),
    Role.MEMBER: frozenset({
        Permission.VIEW_DECISIONS, Permission.CREATE_DECISION, Permission.EDIT_OWN_DRAFT,
        Permission.SUBMIT_DECISION, Permission.COMMENT,
    }),
    Role.VIEWER: frozenset({Permission.VIEW_DECISIONS}),
}

POLICY_PERMISSIONS = frozenset({
    Permission.EDIT_OTHERS_DRAFT, Permission.INVITE_MEMBER, Permission.VIEW_AUDIT,
})


def can(role: Role, permission: Permission, settings=None) -> bool:
    """Centralized permission check. Policy-gated permissions consult org settings."""
    if permission == Permission.EDIT_OTHERS_DRAFT:
        return role == Role.OWNER and bool(settings and settings.allow_owner_edit_others_draft)
    if permission == Permission.INVITE_MEMBER:
        if role == Role.OWNER:
            return True
        if role == Role.REVIEWER:
            return bool(settings and settings.allow_reviewer_invites)
        return False
    if permission == Permission.VIEW_AUDIT:
        if role == Role.OWNER:
            return True
        if role == Role.REVIEWER:
            return bool(settings and settings.allow_reviewer_audit_view)
        return False
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def can_invite_role(inviter_role: Role, target_role: Role) -> bool:
    """Reviewer may only invite member/viewer. Owner may invite any non-owner role."""
    if target_role == Role.OWNER:
        return False
    if inviter_role == Role.OWNER:
        return True
    if inviter_role == Role.REVIEWER:
        return target_role in {Role.MEMBER, Role.VIEWER}
    return False