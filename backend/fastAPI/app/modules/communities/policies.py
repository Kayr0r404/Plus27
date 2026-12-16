"""Community authorisation and business rules.

Defines who may create, modify, or join a community and the invariants
that must hold (e.g. membership roles and limits), independently of
HTTP handling and storage.
"""

from uuid import UUID

from .exceptions import CommunityPermissionError
from .model import CommunityMembership, MemberRole


def can_manage_community(membership: CommunityMembership | None) -> bool:
    return membership is not None and membership.role in {MemberRole.owner, MemberRole.admin}


def can_manage_members(membership: CommunityMembership | None) -> bool:
    return can_manage_community(membership)


def require_membership(membership: CommunityMembership | None) -> CommunityMembership:
    if membership is None:
        raise CommunityPermissionError("Membership required.")
    return membership


def require_community_manager(actor_membership: CommunityMembership | None) -> CommunityMembership:
    membership = require_membership(actor_membership)
    if not can_manage_community(membership):
        raise CommunityPermissionError("Insufficient permissions to manage this community.")
    return membership


def require_self_or_manager(*, actor_id: UUID, target_user_id: UUID, actor_membership: CommunityMembership | None) -> None:
    if actor_id == target_user_id:
        return
    require_community_manager(actor_membership)
