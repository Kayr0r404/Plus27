"""Community domain exceptions.

Declares module-specific error types (e.g. community not found, duplicate
membership, permission denied) that the service raises and the router
translates into HTTP responses.
"""


"""Communities domain errors.

Every error subclasses the shared `AppError` (via a core type that fixes its HTTP status), so
the global handler turns it into the one response shape
`{code, detail, request_id, fields}`. A plain `Exception` subclass would fall through to the
catch-all handler and become a 500.

  * `code` is a stable string the frontend can switch on; `detail` is for humans.
  * Details are fixed text. Never put user input, ids or emails in them.
  * Hidden/removed content raises the same NotFound as content that never existed, so
    the API does not reveal that it exists.
  * `except CommunityError` still catches everything from this module.
"""

from app.core.exceptions import AppError, Conflict, Forbidden, NotFound, ValidationFailed


class CommunityError(AppError):
    """Base error for the communities module."""


# ---- communities ---------------------------------------------------------------------------


class CommunityNotFoundError(CommunityError, NotFound):
    """Raised when a community does not exist."""

    code = "community_not_found"


class CommunitySlugConflictError(CommunityError, Conflict):
    """Raised when a community slug is already in use."""

    code = "community_slug_taken"


# ---- community memberships ----------------------------------------------------------------


class MembershipNotFoundError(CommunityError, NotFound):
    """Raised when a membership does not exist (the user is not a member)."""

    code = "membership_not_found"


class MembershipConflictError(CommunityError, Conflict):
    """Raised when a user is already a member of the community."""

    code = "already_a_member"


class OwnerCannotLeaveError(CommunityError, Conflict):
    """Raised when the community owner tries to leave without handing over ownership."""

    code = "owner_cannot_leave"


# ---- permissions ----------------------------------------------------------------------------


class CommunityPermissionError(CommunityError, Forbidden):
    """Raised when an actor is not allowed to perform an action."""

    code = "community_forbidden"


class NotACommunityMemberError(CommunityError, Forbidden):
    """Raised when an action needs community membership the actor does not have."""

    code = "not_a_community_member"


# ---- groups ---------------------------------------------------------------------------------


class GroupNotFoundError(CommunityError, NotFound):
    """Raised when a group does not exist or is not visible to the caller."""

    code = "group_not_found"


class GroupMemberNotFoundError(CommunityError, NotFound):
    """Raised when a user is not a member of the group."""

    code = "group_member_not_found"


class GroupMemberConflictError(CommunityError, Conflict):
    """Raised when a user is already a member of the group."""

    code = "already_a_group_member"


class GroupFullError(CommunityError, Conflict):
    """Raised when a group has reached its member capacity."""

    code = "group_full"


class GroupPostNotFoundError(CommunityError, NotFound):
    """Raised when a group post does not exist or is not visible to the caller."""

    code = "group_post_not_found"


# ---- events ---------------------------------------------------------------------------------


class EventNotFoundError(CommunityError, NotFound):
    """Raised when an event does not exist, is hidden/removed, or is a draft the caller cannot see."""

    code = "event_not_found"


class EventTimeInvalidError(CommunityError, ValidationFailed):
    """Raised when an event starts in the past or ends before it starts."""

    code = "event_time_invalid"


# ---- posts ----------------------------------------------------------------------------------


class PostNotFoundError(CommunityError, NotFound):
    """Raised when a post does not exist or is not visible to the caller."""

    code = "post_not_found"


class PostCommentNotFoundError(CommunityError, NotFound):
    """Raised when a comment does not exist or is not visible to the caller."""

    code = "comment_not_found"
