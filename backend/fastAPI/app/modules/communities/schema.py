"""Pydantic schemas for the communities module.

Covers request and response shapes for communities, memberships, groups,
group posts, events, posts, likes, and comments.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .model import ContentStatus, EventStatus, GroupRole, MemberRole


# ---------------------------------------------------------------------------
# Shared / pagination

class CursorPage(BaseModel):
    """Keyset pagination metadata returned by list endpoints."""

    next_cursor: str | None = Field(
        default=None,
        description="Opaque cursor for the next page. Null when there are no more results.",
    )
    limit: int = Field(ge=1, description="Maximum number of items requested.")


class StatusUpdateRequest(BaseModel):
    """Generic status change request for moderatable content."""

    status: ContentStatus


# ---------------------------------------------------------------------------
# Communities

class CommunityCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=60, pattern=r"^[a-z0-9-]{2,60}$")
    name: str = Field(min_length=1, max_length=120)
    region: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=2000)


class CommunityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    slug: str
    name: str
    region: str
    description: str
    created_at: datetime
    updated_at: datetime


class CommunityListResponse(BaseModel):
    items: list[CommunityResponse]
    page: CursorPage


# ---------------------------------------------------------------------------
# Community memberships

class MembershipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    community_id: UUID
    role: MemberRole
    is_home: bool
    created_at: datetime
    updated_at: datetime


class MembershipListResponse(BaseModel):
    items: list[MembershipResponse]
    page: CursorPage


class MembershipRoleUpdateRequest(BaseModel):
    role: MemberRole


class SetHomeCommunityRequest(BaseModel):
    community_id: UUID


class JoinCommunityResponse(BaseModel):
    joined: bool = Field(description="True if a new membership was created; false if already a member.")
    community_id: UUID
    user_id: UUID


class LeaveCommunityResponse(BaseModel):
    left: bool = Field(description="True if the membership was removed; false if it did not exist.")
    community_id: UUID
    user_id: UUID


# ---------------------------------------------------------------------------
# Groups

class GroupCreateRequest(BaseModel):
    community_id: UUID
    name: str = Field(min_length=3, max_length=120)
    category: str = Field(min_length=1, max_length=80)
    area: str | None = Field(default=None, max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=10)


class GroupStatusUpdateRequest(BaseModel):
    status: ContentStatus


class GroupResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    community_id: UUID
    owner_id: UUID
    name: str
    category: str
    area: str | None
    description: str
    tags: list[str]
    status: ContentStatus
    created_at: datetime
    updated_at: datetime


class GroupListResponse(BaseModel):
    items: list[GroupResponse]
    page: CursorPage


# ---------------------------------------------------------------------------
# Group members

class GroupMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    group_id: UUID
    user_id: UUID
    role: GroupRole
    created_at: datetime
    updated_at: datetime


class GroupMemberListResponse(BaseModel):
    items: list[GroupMemberResponse]
    page: CursorPage


class GroupMemberRoleUpdateRequest(BaseModel):
    role: GroupRole


class JoinGroupResponse(BaseModel):
    joined: bool = Field(description="True if a new group membership was created; false if already a member.")
    group_id: UUID
    user_id: UUID


class LeaveGroupResponse(BaseModel):
    left: bool = Field(description="True if the group membership was removed; false if it did not exist.")
    group_id: UUID
    user_id: UUID


# ---------------------------------------------------------------------------
# Group posts

class GroupPostCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class GroupPostStatusUpdateRequest(BaseModel):
    status: ContentStatus


class GroupPostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    group_id: UUID
    author_id: UUID
    body: str
    status: ContentStatus
    created_at: datetime
    updated_at: datetime


class GroupPostListResponse(BaseModel):
    items: list[GroupPostResponse]
    page: CursorPage


# ---------------------------------------------------------------------------
# Events

class EventCreateRequest(BaseModel):
    community_id: UUID
    title: str = Field(min_length=3, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    area: str | None = Field(default=None, max_length=100)
    location: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    starts_at: datetime
    ends_at: datetime
    status: EventStatus = EventStatus.draft


class EventStatusUpdateRequest(BaseModel):
    status: EventStatus


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    community_id: UUID
    host_id: UUID
    title: str
    category: str | None
    area: str | None
    location: str
    description: str | None
    starts_at: datetime
    ends_at: datetime
    status: EventStatus
    created_at: datetime
    updated_at: datetime
    interest_count: int | None = Field(
        default=None,
        description="Total interest count when included by the endpoint.",
    )


class EventListResponse(BaseModel):
    items: list[EventResponse]
    page: CursorPage


class EventInterestResponse(BaseModel):
    event_id: UUID
    user_id: UUID
    interested: bool = Field(description="True when interest exists after the operation.")


class EventInterestCountResponse(BaseModel):
    event_id: UUID
    interest_count: int = Field(ge=0)


# ---------------------------------------------------------------------------
# Posts

class PostCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class PostStatusUpdateRequest(BaseModel):
    status: ContentStatus


class PostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    community_id: UUID
    author_id: UUID
    body: str
    like_count: int = Field(ge=0)
    comment_count: int = Field(ge=0)
    status: ContentStatus
    created_at: datetime
    updated_at: datetime


class PostListResponse(BaseModel):
    items: list[PostResponse]
    page: CursorPage


class PostLikeResponse(BaseModel):
    post_id: UUID
    user_id: UUID
    liked: bool = Field(description="True when the like exists after the operation.")


# ---------------------------------------------------------------------------
# Post comments

class PostCommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class PostCommentStatusUpdateRequest(BaseModel):
    status: ContentStatus


class PostCommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    post_id: UUID
    author_id: UUID
    body: str
    status: ContentStatus
    created_at: datetime
    updated_at: datetime


class PostCommentListResponse(BaseModel):
    items: list[PostCommentResponse]
    page: CursorPage
