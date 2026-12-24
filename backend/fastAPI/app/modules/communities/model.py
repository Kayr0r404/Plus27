"""Community persistence models.

Delete rules (the reason for the ondelete choices below):
  * link rows (memberships, group_members, event_interests, post_likes) CASCADE with
    either side, because they are only a relationship;
  * rows that belong to a parent (comments -> post, group_posts -> group) CASCADE with it;
  * references to WHO wrote/owns something and WHERE it lives (owner_id, host_id,
    author_id, community_id on content) are RESTRICT. Erasing a user is a service
    (anonymise, hand over or close their content), never a silent cascade.
User content is hidden/removed with `status`, not deleted, so moderators can restore it.
"""

import enum
from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.basemodel import Base, CreatedAt, Timestamps, UUIDPk


class MemberRole(enum.StrEnum):          # community level
    owner = "owner"
    admin = "admin"
    member = "member"


class GroupRole(enum.StrEnum):           # the group owner is Group.owner_id, not a role
    admin = "admin"
    member = "member"


class ContentStatus(enum.StrEnum):
    active = "active"
    hidden = "hidden"                    # moderator-hidden, restorable
    removed = "removed"                  # taken down


class EventStatus(enum.StrEnum):
    draft = "draft"
    published = "published"
    cancelled = "cancelled"
    completed = "completed"
    hidden = "hidden"
    removed = "removed"


def _enum(cls: type[enum.Enum], name: str) -> SAEnum:
    """VARCHAR + CHECK instead of a native Postgres enum (easy to change in Alembic)."""
    return SAEnum(cls, name=name, native_enum=False, create_constraint=True, length=20)


def _fk(target: str, ondelete: str) -> ForeignKey:
    return ForeignKey(target, ondelete=ondelete)


_NEWEST_ACTIVE = (text("created_at DESC"), text("id DESC"))
_ACTIVE = text("status = 'active'")


class Community(UUIDPk, Timestamps, Base):
    __tablename__ = "communities"
    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9-]{2,60}$'", name="slug_format"),
        CheckConstraint("length(description) <= 2000", name="description_len"),
    )

    slug: Mapped[str] = mapped_column(String(60), unique=True)        # unique => indexed
    name: Mapped[str] = mapped_column(String(120))                    # not unique: two regions may share
    region: Mapped[str] = mapped_column(String(80), index=True)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")


class CommunityMembership(Timestamps, Base):
    __tablename__ = "community_memberships"
    __table_args__ = (
        Index("ix_community_memberships_community_id", "community_id"),
        Index("uq_one_home_community", "user_id", unique=True, postgresql_where=text("is_home")),
        Index("uq_one_owner_per_community", "community_id", unique=True,
              postgresql_where=text("role = 'owner'")),
    )

    user_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "CASCADE"), primary_key=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, _fk("communities.id", "CASCADE"), primary_key=True)
    role: Mapped[MemberRole] = mapped_column(
        _enum(MemberRole, "member_role"), default=MemberRole.member, server_default="member"
    )
    is_home: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class Group(UUIDPk, Timestamps, Base):
    __tablename__ = "groups"
    __table_args__ = (
        CheckConstraint("length(name) >= 3", name="name_len"),
        CheckConstraint("length(description) <= 2000", name="description_len"),
        CheckConstraint("cardinality(tags) <= 10", name="tags_max"),
        Index("ix_groups_community_newest", "community_id", *_NEWEST_ACTIVE, postgresql_where=_ACTIVE),
        Index("ix_groups_owner_id", "owner_id"),
    )

    community_id: Mapped[UUID] = mapped_column(Uuid, _fk("communities.id", "RESTRICT"))
    owner_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "RESTRICT"))
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(80))
    area: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    status: Mapped[ContentStatus] = mapped_column(
        _enum(ContentStatus, "content_status"), default=ContentStatus.active, server_default="active"
    )


class GroupMember(Timestamps, Base):
    __tablename__ = "group_members"
    __table_args__ = (Index("ix_group_members_user_id", "user_id"),)

    group_id: Mapped[UUID] = mapped_column(Uuid, _fk("groups.id", "CASCADE"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "CASCADE"), primary_key=True)
    role: Mapped[GroupRole] = mapped_column(
        _enum(GroupRole, "group_role"), default=GroupRole.member, server_default="member"
    )


class GroupPost(UUIDPk, Timestamps, Base):
    __tablename__ = "group_posts"
    __table_args__ = (
        CheckConstraint("length(body) BETWEEN 1 AND 5000", name="body_len"),
        Index("ix_group_posts_group_newest", "group_id", *_NEWEST_ACTIVE, postgresql_where=_ACTIVE),
        Index("ix_group_posts_author_id", "author_id"),
    )

    group_id: Mapped[UUID] = mapped_column(Uuid, _fk("groups.id", "CASCADE"))
    author_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "RESTRICT"))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[ContentStatus] = mapped_column(
        _enum(ContentStatus, "content_status"), default=ContentStatus.active, server_default="active"
    )


class Event(UUIDPk, Timestamps, Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("ends_at >= starts_at", name="ends_after_starts"),
        CheckConstraint("length(title) >= 3", name="title_len"),
        Index("ix_events_community_starts", "community_id", "starts_at", "id",
              postgresql_where=text("status = 'published'")),
        Index("ix_events_host_id", "host_id"),
    )

    community_id: Mapped[UUID] = mapped_column(Uuid, _fk("communities.id", "RESTRICT"))
    host_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "RESTRICT"))
    title: Mapped[str] = mapped_column(String(100))
    category: Mapped[str | None] = mapped_column(String(100))
    area: Mapped[str | None] = mapped_column(String(100))
    location: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(String(2000))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[EventStatus] = mapped_column(
        _enum(EventStatus, "event_status"), default=EventStatus.draft, server_default="draft"
    )


class EventInterest(CreatedAt, Base):
    __tablename__ = "event_interests"
    __table_args__ = (Index("ix_event_interests_user_id", "user_id"),)

    event_id: Mapped[UUID] = mapped_column(Uuid, _fk("events.id", "CASCADE"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "CASCADE"), primary_key=True)


class Post(UUIDPk, Timestamps, Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint("length(body) BETWEEN 1 AND 5000", name="body_len"),
        CheckConstraint("like_count >= 0 AND comment_count >= 0", name="counts_non_negative"),
        Index("ix_posts_community_newest", "community_id", *_NEWEST_ACTIVE, postgresql_where=_ACTIVE),
        Index("ix_posts_author_id", "author_id"),
    )

    community_id: Mapped[UUID] = mapped_column(Uuid, _fk("communities.id", "RESTRICT"))
    author_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "RESTRICT"))
    body: Mapped[str] = mapped_column(Text)
    # Denormalised counters: change them in the SAME transaction as the like/comment row
    # (service, or a trigger in the migration), so list pages never run COUNT(*) per post.
    like_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    comment_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[ContentStatus] = mapped_column(
        _enum(ContentStatus, "content_status"), default=ContentStatus.active, server_default="active"
    )


class PostLike(CreatedAt, Base):
    __tablename__ = "post_likes"
    __table_args__ = (Index("ix_post_likes_user_id", "user_id"),)

    post_id: Mapped[UUID] = mapped_column(Uuid, _fk("posts.id", "CASCADE"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "CASCADE"), primary_key=True)


class PostComment(UUIDPk, Timestamps, Base):
    __tablename__ = "post_comments"
    __table_args__ = (
        CheckConstraint("length(body) BETWEEN 1 AND 2000", name="body_len"),
        Index("ix_post_comments_post_oldest", "post_id", "created_at", "id", postgresql_where=_ACTIVE),
        Index("ix_post_comments_author_id", "author_id"),
    )

    post_id: Mapped[UUID] = mapped_column(Uuid, _fk("posts.id", "CASCADE"))
    author_id: Mapped[UUID] = mapped_column(Uuid, _fk("users.id", "RESTRICT"))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[ContentStatus] = mapped_column(
        _enum(ContentStatus, "content_status"), default=ContentStatus.active, server_default="active"
    )