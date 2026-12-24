"""Community repository: queries only.

Rules this file keeps (same as every module in plus27):
  * no business rules, no HTTP errors, no commit/begin: the service owns the transaction
    (`async with db.begin():`) and calls these inside it; methods only flush;
  * lists use KEYSET pagination: pass `after=(sort_value, id)` decoded by the service from
    the cursor, and get back up to `limit + 1` rows so the service can tell if there is more;
  * user content is never hard-deleted: `set_*_status` hides or removes it (restorable);
    only link rows (memberships, likes, ...) are really deleted;
  * `get_*` hide hidden/removed content unless `visible_only=False` (moderators);
  * counters (post likes/comments) are changed here, in the same statement flow as the
    row that causes them, so they cannot drift.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import TypeVar
from uuid import UUID

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.basemodel import Base
from .model import (
    Community,
    CommunityMembership,
    ContentStatus,
    Event,
    EventInterest,
    EventStatus,
    Group,
    GroupMember,
    GroupPost,
    GroupRole,
    MemberRole,
    Post,
    PostComment,
    PostLike,
)

Cursor = tuple[datetime, UUID]
ModelT = TypeVar("ModelT", bound=Base)


class CommunityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def __flush(self) -> None:
        """Write pending changes to the database without committing.

        The service edits an object it loaded (`group.name = 'x'`) and then calls this.
        """
        await self.session.flush()

    async def __create(self, obj: ModelT) -> ModelT:
        self.session.add(obj)
        await self.__flush()
        return obj

    async def __list_query(
        self,
        model: type[ModelT],
        *,
        region: str | None = None,
        limit: int = 20,
        after: Cursor | None = None,
    ) -> list[ModelT]:
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = select(model)

        if region is not None:
            stmt = stmt.where(model.region == region)

        if after is not None:
            after_created_at, after_id = after
            stmt = stmt.where(
                tuple_(model.created_at, model.id) < (after_created_at, after_id)
            )

        stmt = stmt.order_by(model.created_at.desc(), model.id.desc()).limit(limit + 1)

        return list((await self.session.scalars(stmt)).all())

    async def __get_active(
        self, model: type[ModelT], obj_id: UUID, *, visible_only: bool
    ) -> ModelT | None:
        """Fetch one content row by id, hiding hidden/removed rows unless `visible_only=False`."""
        if not visible_only:
            return await self.session.get(model, obj_id)
        stmt = select(model).where(
            model.id == obj_id, model.status == ContentStatus.active
        )
        return await self.session.scalar(stmt)

    # ------------------------------------------------------------------ communities

    async def get_community_by_id(self, community_id: UUID) -> Community | None:
        """Fetch one community by its UUID.

        Returns None if it does not exist.
        """
        return await self.session.get(Community, community_id)

    async def get_community_by_slug(self, slug: str) -> Community | None:
        """Fetch one community by its URL slug (e.g. 'soweto'), which is what routes use.

        Returns None if it does not exist.
        """
        stmt = select(Community).where(Community.slug == slug)
        return await self.session.scalar(stmt)

    async def list_communities(
        self, *, region: str | None = None, limit: int = 20, after: Cursor | None = None
    ) -> list[Community]:
        """List communities, newest first, optionally only one region.

        Keyset-paged: returns up to `limit + 1` rows so the service can tell if another page exists.
        """
        return await self.__list_query(Community, region=region, limit=limit, after=after)

    async def create_community(self, community: Community) -> Community:
        """Add the community and flush, so its `id` and timestamps are filled in.

        There is no delete_community: groups, events and posts reference it with RESTRICT.
        """
        return await self.__create(community)

    # ------------------------------------------------------------------ memberships

    async def get_membership(
        self, *, user_id: UUID, community_id: UUID
    ) -> CommunityMembership | None:
        """Fetch one membership by its composite key (user_id, community_id).

        Use it for 'is this user a member, and with what role?'. Returns None if not a member.
        """
        return await self.session.get(CommunityMembership, (user_id, community_id))

    async def get_home_membership(self, user_id: UUID) -> CommunityMembership | None:
        """Return the user's single home-community membership, or None if they have not set one."""
        stmt = select(CommunityMembership).where(
            CommunityMembership.user_id == user_id,
            CommunityMembership.is_home.is_(True),
        )
        return await self.session.scalar(stmt)

    async def list_memberships_for_community(
        self, community_id: UUID, *, limit: int = 50, after: Cursor | None = None
    ) -> list[CommunityMembership]:
        """List the members of a community, newest first, keyset-paged (limit + 1 rows returned)."""
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = select(CommunityMembership).where(
            CommunityMembership.community_id == community_id
        )
        if after is not None:
            after_created_at, after_user_id = after
            stmt = stmt.where(
                tuple_(CommunityMembership.created_at, CommunityMembership.user_id)
                < (after_created_at, after_user_id)
            )
        stmt = stmt.order_by(
            CommunityMembership.created_at.desc(), CommunityMembership.user_id.desc()
        ).limit(limit + 1)
        return list((await self.session.scalars(stmt)).all())

    async def list_memberships_for_user(
        self, user_id: UUID, *, limit: int = 100
    ) -> list[CommunityMembership]:
        """List the communities a user belongs to, oldest first, capped at `limit` (default 100)."""
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = (
            select(CommunityMembership)
            .where(CommunityMembership.user_id == user_id)
            .order_by(
                CommunityMembership.created_at.asc(),
                CommunityMembership.community_id.asc(),
            )
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())

    async def add_membership(
        self, *, user_id: UUID, community_id: UUID, role: MemberRole = MemberRole.member
    ) -> bool:
        """Join a community.

        Returns True if a row was added, False if the user already belonged (idempotent, never
        raises IntegrityError).
        """
        stmt = (
            insert(CommunityMembership)
            .values(user_id=user_id, community_id=community_id, role=role)
            .on_conflict_do_nothing(
                index_elements=[
                    CommunityMembership.user_id,
                    CommunityMembership.community_id,
                ]
            )
            .returning(CommunityMembership.user_id)
        )
        result = await self.session.execute(stmt)
        await self.__flush()
        return result.scalar_one_or_none() is not None

    async def set_membership_role(
        self, *, user_id: UUID, community_id: UUID, role: MemberRole
    ) -> bool:
        """Change a member's role.

        Returns False if the user is not a member of that community.
        """
        membership = await self.session.get(
            CommunityMembership, (user_id, community_id), populate_existing=True
        )
        if membership is None:
            return False
        membership.role = role
        await self.__flush()
        return True

    async def set_home_community(self, *, user_id: UUID, community_id: UUID) -> bool:
        """Make this the user's single home community.

        Unsets the previous home first, because `uq_one_home_community` allows only one per user.
        Returns False, with no change, if the user is not a member.
        """
        membership = await self.session.get(CommunityMembership, (user_id, community_id))
        if membership is None:
            return False

        unset_stmt = (
            update(CommunityMembership)
            .where(
                CommunityMembership.user_id == user_id,
                CommunityMembership.is_home.is_(True),
            )
            .values(is_home=False)
        )
        await self.session.execute(unset_stmt)
        # Core DML bypasses the identity map; refresh it before setting the new home.
        self.session.expire_all()

        membership = await self.session.get(CommunityMembership, (user_id, community_id))
        membership.is_home = True
        await self.__flush()
        return True

    async def remove_membership(self, *, user_id: UUID, community_id: UUID) -> bool:
        """Leave a community (a real delete: this is a link row). Returns True if a row was removed."""
        membership = await self.session.get(CommunityMembership, (user_id, community_id))
        if membership is None:
            return False
        await self.session.delete(membership)
        await self.__flush()
        return True

    # ------------------------------------------------------------------ groups

    async def get_group_by_id(
        self, group_id: UUID, *, visible_only: bool = True
    ) -> Group | None:
        """Fetch one group by id.

        By default hidden or removed groups return None; moderators pass `visible_only=False`.
        """
        return await self.__get_active(Group, group_id, visible_only=visible_only)

    async def list_groups_for_community(
        self, community_id: UUID, *, limit: int = 20, after: Cursor | None = None
    ) -> list[Group]:
        """List active groups in a community, newest first, keyset-paged (limit + 1 rows returned)."""
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = select(Group).where(
            Group.community_id == community_id,
            Group.status == ContentStatus.active,
        )
        if after is not None:
            after_created_at, after_id = after
            stmt = stmt.where(
                tuple_(Group.created_at, Group.id) < (after_created_at, after_id)
            )
        stmt = stmt.order_by(Group.created_at.desc(), Group.id.desc()).limit(limit + 1)
        return list((await self.session.scalars(stmt)).all())

    async def create_group(self, group: Group) -> Group:
        """Add the group and flush, so its `id` and timestamps are filled in."""
        return await self.__create(group)

    async def set_group_status(self, group_id: UUID, status: ContentStatus) -> bool:
        """Hide, remove or restore a group (groups are never hard-deleted).

        Returns False if the group does not exist.
        """
        group = await self.session.get(Group, group_id, populate_existing=True)
        if group is None:
            return False
        group.status = status
        await self.__flush()
        return True

    # ------------------------------------------------------------------ group members

    async def get_group_member(
        self, *, group_id: UUID, user_id: UUID
    ) -> GroupMember | None:
        """Fetch one group membership by (group_id, user_id).

        Use it for 'is this user in the group, and as what role?'. Returns None if not a member.
        """
        return await self.session.get(GroupMember, (group_id, user_id))

    async def list_group_members(
        self, group_id: UUID, *, limit: int = 50, after: Cursor | None = None
    ) -> list[GroupMember]:
        """List a group's members, newest first, keyset-paged (limit + 1 rows returned)."""
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = select(GroupMember).where(GroupMember.group_id == group_id)
        if after is not None:
            after_created_at, after_user_id = after
            stmt = stmt.where(
                tuple_(GroupMember.created_at, GroupMember.user_id)
                < (after_created_at, after_user_id)
            )
        stmt = stmt.order_by(
            GroupMember.created_at.desc(), GroupMember.user_id.desc()
        ).limit(limit + 1)
        return list((await self.session.scalars(stmt)).all())

    async def count_group_members(self, group_id: UUID) -> int:
        """Return how many members a group has. Used for capacity checks."""
        stmt = (
            select(func.count())
            .select_from(GroupMember)
            .where(GroupMember.group_id == group_id)
        )
        return await self.session.scalar(stmt) or 0

    async def add_group_member(
        self, *, group_id: UUID, user_id: UUID, role: GroupRole = GroupRole.member
    ) -> bool:
        """Join a group.

        Returns True if added, False if the user was already a member (idempotent).
        """
        stmt = (
            insert(GroupMember)
            .values(group_id=group_id, user_id=user_id, role=role)
            .on_conflict_do_nothing(
                index_elements=[GroupMember.group_id, GroupMember.user_id]
            )
            .returning(GroupMember.group_id)
        )
        result = await self.session.execute(stmt)
        await self.__flush()
        return result.scalar_one_or_none() is not None

    async def set_group_member_role(
        self, *, group_id: UUID, user_id: UUID, role: GroupRole
    ) -> bool:
        """Promote or demote a group member (member/admin). Returns False if they are not in the group.

        The group owner is `Group.owner_id`, not a role.
        """
        member = await self.session.get(
            GroupMember, (group_id, user_id), populate_existing=True
        )
        if member is None:
            return False
        member.role = role
        await self.__flush()
        return True

    async def remove_group_member(self, *, group_id: UUID, user_id: UUID) -> bool:
        """Leave or remove a member (a real delete: this is a link row). Returns True if a row was removed."""
        member = await self.session.get(GroupMember, (group_id, user_id))
        if member is None:
            return False
        await self.session.delete(member)
        await self.__flush()
        return True

    # ------------------------------------------------------------------ group posts

    async def get_group_post_by_id(
        self, post_id: UUID, *, visible_only: bool = True
    ) -> GroupPost | None:
        """Fetch one group post by id.

        By default hidden or removed posts return None; moderators pass `visible_only=False`.
        """
        return await self.__get_active(GroupPost, post_id, visible_only=visible_only)

    async def list_group_posts(
        self, group_id: UUID, *, limit: int = 20, after: Cursor | None = None
    ) -> list[GroupPost]:
        """List active posts in a group, newest first, keyset-paged (limit + 1 rows returned)."""
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = select(GroupPost).where(
            GroupPost.group_id == group_id,
            GroupPost.status == ContentStatus.active,
        )
        if after is not None:
            after_created_at, after_id = after
            stmt = stmt.where(
                tuple_(GroupPost.created_at, GroupPost.id) < (after_created_at, after_id)
            )
        stmt = stmt.order_by(GroupPost.created_at.desc(), GroupPost.id.desc()).limit(
            limit + 1
        )
        return list((await self.session.scalars(stmt)).all())

    async def create_group_post(self, post: GroupPost) -> GroupPost:
        """Add the group post and flush, so its `id` and timestamps are filled in."""
        return await self.__create(post)

    async def set_group_post_status(
        self, post_id: UUID, status: ContentStatus
    ) -> bool:
        """Moderation: hide, remove or restore a group post. Returns False if it does not exist."""
        post = await self.session.get(GroupPost, post_id, populate_existing=True)
        if post is None:
            return False
        post.status = status
        await self.__flush()
        return True

    # ------------------------------------------------------------------ events

    async def get_event_by_id(
        self, event_id: UUID, *, visible_only: bool = True
    ) -> Event | None:
        """Fetch one event by id.

        Hidden and removed events return None by default. Drafts ARE returned: the service decides
        that only the host may see them.
        """
        if not visible_only:
            return await self.session.get(Event, event_id)
        stmt = select(Event).where(
            Event.id == event_id,
            Event.status.notin_([EventStatus.hidden, EventStatus.removed]),
        )
        return await self.session.scalar(stmt)

    async def list_events_for_community(
        self,
        community_id: UUID,
        *,
        status: EventStatus = EventStatus.published,
        starts_after: datetime | None = None,
        limit: int = 20,
        after: Cursor | None = None,  # (starts_at, id), soonest first
    ) -> list[Event]:
        """List a community's events, soonest first, keyset-paged on (starts_at, id).

        `status` defaults to published; `starts_after` limits to events starting at or after that time.
        """
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = select(Event).where(
            Event.community_id == community_id,
            Event.status == status,
        )
        if starts_after is not None:
            stmt = stmt.where(Event.starts_at >= starts_after)
        if after is not None:
            after_starts_at, after_id = after
            stmt = stmt.where(
                tuple_(Event.starts_at, Event.id) > (after_starts_at, after_id)
            )
        stmt = stmt.order_by(Event.starts_at.asc(), Event.id.asc()).limit(limit + 1)
        return list((await self.session.scalars(stmt)).all())

    async def create_event(self, event: Event) -> Event:
        """Add the event and flush, so its `id` and timestamps are filled in."""
        return await self.__create(event)

    async def set_event_status(self, event_id: UUID, status: EventStatus) -> bool:
        """Publish, cancel, complete, hide or remove an event. Returns False if it does not exist."""
        event = await self.session.get(Event, event_id, populate_existing=True)
        if event is None:
            return False
        event.status = status
        await self.__flush()
        return True

    # ------------------------------------------------------------------ event interests

    async def get_event_interest(
        self, *, event_id: UUID, user_id: UUID
    ) -> EventInterest | None:
        """Has this user marked interest in this event? Returns the row, or None."""
        return await self.session.get(EventInterest, (event_id, user_id))

    async def add_event_interest(self, *, event_id: UUID, user_id: UUID) -> bool:
        """Mark interest in an event.

        Returns True if added, False if the user had already marked it (idempotent).
        """
        stmt = (
            insert(EventInterest)
            .values(event_id=event_id, user_id=user_id)
            .on_conflict_do_nothing(
                index_elements=[EventInterest.event_id, EventInterest.user_id]
            )
            .returning(EventInterest.user_id)
        )
        result = await self.session.execute(stmt)
        await self.__flush()
        return result.scalar_one_or_none() is not None

    async def remove_event_interest(self, *, event_id: UUID, user_id: UUID) -> bool:
        """Remove a user's interest (a real delete: this is a link row). Returns True if a row was removed."""
        interest = await self.session.get(EventInterest, (event_id, user_id))
        if interest is None:
            return False
        await self.session.delete(interest)
        await self.__flush()
        return True

    async def count_event_interests(self, event_id: UUID) -> int:
        """Return the interest count for one event."""
        stmt = (
            select(func.count())
            .select_from(EventInterest)
            .where(EventInterest.event_id == event_id)
        )
        return await self.session.scalar(stmt) or 0

    async def count_interests_for_events(
        self, event_ids: Sequence[UUID]
    ) -> dict[UUID, int]:
        """Return `{event_id: count}` for a whole page of events in one query.

        Use it instead of calling count_event_interests per event (avoids N+1). Events with no
        interest are absent from the dict.
        """
        if not event_ids:
            return {}
        stmt = (
            select(EventInterest.event_id, func.count())
            .where(EventInterest.event_id.in_(event_ids))
            .group_by(EventInterest.event_id)
        )
        return {event_id: count for event_id, count in await self.session.execute(stmt)}

    # ------------------------------------------------------------------ posts

    async def get_post_by_id(
        self, post_id: UUID, *, visible_only: bool = True
    ) -> Post | None:
        """Fetch one community post by id.

        By default hidden or removed posts return None; moderators pass `visible_only=False`.
        """
        return await self.__get_active(Post, post_id, visible_only=visible_only)

    async def list_posts_for_community(
        self, community_id: UUID, *, limit: int = 20, after: Cursor | None = None
    ) -> list[Post]:
        """The community feed: active posts, newest first, keyset-paged (limit + 1 rows returned)."""
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = select(Post).where(
            Post.community_id == community_id,
            Post.status == ContentStatus.active,
        )
        if after is not None:
            after_created_at, after_id = after
            stmt = stmt.where(
                tuple_(Post.created_at, Post.id) < (after_created_at, after_id)
            )
        stmt = stmt.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit + 1)
        return list((await self.session.scalars(stmt)).all())

    async def create_post(self, post: Post) -> Post:
        """Add the post and flush, so its `id` and timestamps are filled in."""
        return await self.__create(post)

    async def set_post_status(self, post_id: UUID, status: ContentStatus) -> bool:
        """Moderation: hide, remove or restore a post. Returns False if it does not exist."""
        post = await self.session.get(Post, post_id, populate_existing=True)
        if post is None:
            return False
        post.status = status
        await self.__flush()
        return True

    # ------------------------------------------------------------------ post likes (+ like_count)

    async def get_post_like(self, *, post_id: UUID, user_id: UUID) -> PostLike | None:
        """Has this user liked this post? Returns the row, or None."""
        return await self.session.get(PostLike, (post_id, user_id))

    async def add_post_like(self, *, post_id: UUID, user_id: UUID) -> bool:
        """Record a like and add 1 to `Post.like_count`, only if the like is new.

        Returns True if it was new, False if the user had already liked it, so a double click cannot
        double count.
        """
        stmt = (
            insert(PostLike)
            .values(post_id=post_id, user_id=user_id)
            .on_conflict_do_nothing(
                index_elements=[PostLike.post_id, PostLike.user_id]
            )
            .returning(PostLike.user_id)
        )
        result = await self.session.execute(stmt)
        if result.scalar_one_or_none() is None:
            return False

        post = await self.session.get(
            Post, post_id, with_for_update=True, populate_existing=True
        )
        if post is not None:
            post.like_count += 1
        await self.__flush()
        return True

    async def remove_post_like(self, *, post_id: UUID, user_id: UUID) -> bool:
        """Remove a like and subtract 1 from `Post.like_count`, only if the like existed. Returns
        True if one was removed."""
        post_like = await self.session.get(PostLike, (post_id, user_id))
        if post_like is None:
            return False
        await self.session.delete(post_like)

        post = await self.session.get(
            Post, post_id, with_for_update=True, populate_existing=True
        )
        if post is not None:
            post.like_count -= 1
        await self.__flush()
        return True

    # ------------------------------------------------------------------ post comments (+ comment_count)

    async def get_post_comment_by_id(
        self, comment_id: UUID, *, visible_only: bool = True
    ) -> PostComment | None:
        """Fetch one comment by id.

        By default hidden or removed comments return None; moderators pass `visible_only=False`.
        """
        return await self.__get_active(
            PostComment, comment_id, visible_only=visible_only
        )

    async def list_post_comments(
        self, post_id: UUID, *, limit: int = 50, after: Cursor | None = None
    ) -> list[PostComment]:
        """List a post's active comments, oldest first (reading order), keyset-paged (limit + 1 rows
        returned)."""
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = select(PostComment).where(
            PostComment.post_id == post_id,
            PostComment.status == ContentStatus.active,
        )
        if after is not None:
            after_created_at, after_id = after
            stmt = stmt.where(
                tuple_(PostComment.created_at, PostComment.id)
                > (after_created_at, after_id)
            )
        stmt = stmt.order_by(PostComment.created_at.asc(), PostComment.id.asc()).limit(
            limit + 1
        )
        return list((await self.session.scalars(stmt)).all())

    async def create_post_comment(self, comment: PostComment) -> PostComment:
        """Add the comment and add 1 to `Post.comment_count`."""
        await self.__create(comment)
        post = await self.session.get(
            Post, comment.post_id, with_for_update=True, populate_existing=True
        )
        if post is not None:
            post.comment_count += 1
        await self.__flush()
        return comment

    async def set_post_comment_status(
        self, comment_id: UUID, status: ContentStatus
    ) -> bool:
        """Hide, remove or restore a comment. Returns False if it does not exist.

        `comment_count` counts ACTIVE comments, so it changes only when the comment moves into or
        out of 'active' (a repeated removal does not subtract twice). The comment row is locked
        first so two moderators cannot race.
        """
        comment = await self.session.get(
            PostComment, comment_id, with_for_update=True, populate_existing=True
        )
        if comment is None:
            return False

        was_active = comment.status == ContentStatus.active
        will_be_active = status == ContentStatus.active
        comment.status = status
        if was_active != will_be_active:
            post = await self.session.get(
                Post, comment.post_id, with_for_update=True, populate_existing=True
            )
            if post is not None:
                post.comment_count += 1 if will_be_active else -1
        await self.__flush()
        return True
