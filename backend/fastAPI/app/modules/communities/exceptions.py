"""Community domain exceptions.

Declares module-specific error types (e.g. community not found, duplicate
membership, permission denied) that the service raises and the router
translates into HTTP responses.
"""


class CommunityError(Exception):
    """Base error for the communities module."""


class CommunityNotFoundError(CommunityError):
    """Raised when a community does not exist."""


class CommunitySlugConflictError(CommunityError):
    """Raised when a community slug is already in use."""


class MembershipNotFoundError(CommunityError):
    """Raised when a membership does not exist."""


class MembershipConflictError(CommunityError):
    """Raised when a user is already a member of the community."""


class CommunityPermissionError(CommunityError):
    """Raised when an actor is not allowed to perform an action."""
