from __future__ import annotations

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
from .exceptions import *
from app.modules.identity.model import User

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

    async def __create(self, obj):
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
                tuple_(model.created_at, model.id)
                < tuple_(after_created_at, after_id)
            )

        stmt = (
            stmt
            .order_by(
                model.created_at.desc(),
                model.id.desc(),
            )
            .limit(limit + 1)
        )

        result = await self.session.scalars(stmt)

        return list(result.all())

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

    async def get_membership(self, *, user_id: UUID, community_id: UUID) -> CommunityMembership | None:
        """Fetch one membership by its composite key (user_id, community_id).

        Use it for 'is this user a member, and with what role?'. Returns None if not a member.
        """
        return await self.session.get(CommunityMembership, (user_id, community_id))

    async def get_home_membership(self, user_id: UUID) -> CommunityMembership | None:
        """Return the user's single home-community membership, or None if they have not set one."""
        ...

    
    async def list_memberships_for_community(self,community_id: UUID,*,limit: int = 50,after: Cursor | None = None,) -> list[User]:
        """List community memberships, newest first, using keyset pagination."""

        if limit < 1:
            raise ValueError("Limit cannot be less than one.")

        stmt = (
            select(User)
            .join(
                CommunityMembership,
                CommunityMembership.user_id == User.id,
            )
            .where(
                CommunityMembership.community_id == community_id
            )
        )

        if after is not None:
            after_created_at, after_user_id = after

            stmt = stmt.where(
                tuple_(
                    CommunityMembership.created_at,
                    CommunityMembership.user_id,
                )
                < tuple_(after_created_at, after_user_id)
            )

        stmt = (
            stmt
            .order_by(
                CommunityMembership.created_at.desc(),
                CommunityMembership.user_id.desc(),
            )
            .limit(limit + 1)
        )

        result = await self.session.scalars(stmt)

        return list(result.all())


    async def list_memberships_for_user(
        self, user_id: UUID, *, limit: int = 100
    ) -> list[CommunityMembership]:
        """List the communities a user belongs to, oldest first, capped at `limit` (default 100)."""
        if limit < 1:
            raise ValueError("limit must be >= 1")

        stmt = (
            select(CommunityMembership)
            .where(CommunityMembership.user_id == user_id)
            .order_by(CommunityMembership.created_at.asc(), CommunityMembership.community_id.asc())
            .limit(limit)
        )
        return list((await self.session.scalars(stmt)).all())

    async def add_membership(self, *, user_id: UUID, community_id: UUID, role: MemberRole = MemberRole.member) -> bool:
        """Join a community.

        Returns True if a row was added, False if the user already belonged (idempotent, never
        raises IntegrityError).
        """

        stmt = (
            insert(CommunityMembership)
            .values(
                user_id=user_id,
                community_id=community_id,
                role=role,
            )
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

    async def set_membership_role(self, *, user_id: UUID, community_id: UUID, role: MemberRole) -> bool:
        """Change a member's role.

        Returns False if the user is not a member of that community.
        """
        stmt = (
        update(CommunityMembership)
        .where(
            CommunityMembership.user_id == user_id,
            CommunityMembership.community_id == community_id,
        )
        .values(role=role)
        .returning(CommunityMembership.user_id)
        )

        result = await self.session.execute(stmt)
        await self.__flush()

        return result.scalar_one_or_none() is not None
        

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

        stmt = (
            update(CommunityMembership)
            .where(
                CommunityMembership.community_id == community_id,
                CommunityMembership.user_id == user_id,
            )
            .values(is_home=True)
            .returning(CommunityMembership.is_home)
        )
        result = await self.session.execute(stmt)
        await self.__flush()
        return result.scalar_one_or_none() is not None

    async def remove_membership(
        self,
        *,
        user_id: UUID,
        community_id: UUID,
    ) -> bool:
        """Leave a community.

        Returns True if the membership was removed, False if it didn't exist.
        """

        membership = await self.session.get(
            CommunityMembership,
            (user_id, community_id),
        )

        if membership is None:
            return False

        await self.session.delete(membership)
        await self.__flush()

        return True

    # ------------------------------------------------------------------ groups

    async def get_group_by_id(self, group_id: UUID, *, visible_only: bool = True) -> Group | None:
        """Fetch one group by id.

        By default hidden or removed groups return None; moderators pass `visible_only=False`.
        """
        return await self.session.get(Group, group_id)

    async def list_groups_for_community(
        self, community_id: UUID, *, limit: int = 20, after: Cursor | None = None
    ) -> list[Group]:
        """List active groups in a community, newest first, keyset-paged (limit + 1 rows returned)."""
        ...

    async def create_group(self, group: Group) -> Group:
        """Add the group and flush, so its `id` and timestamps are filled in."""
        return await self.__create(group)

    async def set_group_status(self, group_id: UUID, status: ContentStatus) -> bool:
        """Hide, remove or restore a group (groups are never hard-deleted).

        Returns False if the group does not exist.
        """
        stmt = (
            update(Group)
            .where(Group.id == group_id)
            .values(status=status)
            .returning(Group.status)
        )
        
        result = await self.session.execute(stmt)
        await self.__flush()
        return result.scalar_one_or_none() is not None
    # ------------------------------------------------------------------ group members

    async def get_group_member(self, *, group_id: UUID, user_id: UUID) -> GroupMember | None:
        """Fetch one group membership by (group_id, user_id).

        Use it for 'is this user in the group, and as what role?'. Returns None if not a member.
        """
        return await self.session.get(GroupMember, (group_id, user_id))

    async def list_group_members(
        self, group_id: UUID, *, limit: int = 50, after: Cursor | None = None
    ) -> list[GroupMember]:
        """List a group's members, newest first, keyset-paged (limit + 1 rows returned)."""
        ...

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
            .values(
                group_id=group_id,
                user_id=user_id,
                role=role
            )
            .on_conflict_do_nothing(
                index_elements=[GroupMember.group_id, GroupMember.user_id]
            )
            .returning(GroupMember.group_id)
        )

        rslt = await self.session.execute(statement=stmt)
        await self.__flush()
        return rslt.scalar_one_or_none() is not None

    async def set_group_member_role(self, *, group_id: UUID, user_id: UUID, role: GroupRole) -> bool:
        """Promote or demote a group member (member/admin). Returns False if they are not in the group.

        The group owner is `Group.owner_id`, not a role.
        """
        stmt = (
            update(GroupMember)
            .where(GroupMember.group_id == group_id, GroupMember.user_id == user_id)
            .values(role=role)
            .returning(GroupMember.role)
        )
        
        rslt = await self.session.execute(statement=stmt)
        await self.__flush()
        return rslt.scalar_one_or_none() is not None

    async def remove_group_member(self, *, group_id: UUID, user_id: UUID) -> bool:
        """Leave or remove a member (a real delete: this is a link row). Returns True if a row was removed."""
        member = await self.session.get(
            GroupMember,
            (group_id, user_id),
        )
        
        if member is None:
            return False

        await self.session.delete(member)
        await self.__flush()

        return True

    # ------------------------------------------------------------------ group posts

    async def get_group_post_by_id(self, post_id: UUID, *, visible_only: bool = True) -> GroupPost | None:
        """Fetch one group post by id.

        By default hidden or removed posts return None; moderators pass `visible_only=False`.
        """
        ...

    async def list_group_posts(
        self, group_id: UUID, *, limit: int = 20, after: Cursor | None = None
    ) -> list[GroupPost]:
        """List active posts in a group, newest first, keyset-paged (limit + 1 rows returned)."""
        ...

    async def create_group_post(self, post: GroupPost) -> GroupPost:
        """Add the group post and flush, so its `id` and timestamps are filled in."""
        return await self.__create(post)

    async def set_group_post_status(self, post_id: UUID, status: ContentStatus) -> bool:
        """Moderation: hide, remove or restore a group post. Returns False if it does not exist."""
        ...

    # ------------------------------------------------------------------ events

    async def get_event_by_id(self, event_id: UUID, *, visible_only: bool = True) -> Event | None:
        """Fetch one event by id.

        Hidden and removed events return None by default. Drafts ARE returned: the service decides
        that only the host may see them.
        """
        ...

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
        ...

    async def create_event(self, event: Event) -> Event:
        """Add the event and flush, so its `id` and timestamps are filled in."""
        return await self.__create(event)

    async def set_event_status(self, event_id: UUID, status: EventStatus) -> bool:
        """Publish, cancel, complete, hide or remove an event. Returns False if it does not exist."""
        ...

    # ------------------------------------------------------------------ event interests

    async def get_event_interest(
            self,
            *,
            event_id: UUID,
            user_id: UUID
        ) -> EventInterest | None:
        """Check whether a user has marked interest in an event.

        Returns the EventInterest row if it exists, otherwise None.
        """
        stmt = select(EventInterest).where(
            EventInterest.event_id == event_id,
            EventInterest.user_id == user_id
        )

        return await self.session.scalar(stmt)
    async def add_event_interest(self, *, event_id: UUID, user_id: UUID) -> bool:
        """Mark interest in an event.

        Returns True if added, False if the user had already marked it (idempotent).
        """
        event_interest = await self.__create(EventInterest(event_id=event_id, user_id=user_id))
        if event_interest is None:
            return False
        
        return True
    
    async def remove_event_interest(self, *, event_id: UUID, user_id: UUID) -> bool:
        """Remove a user's interest (a real delete: this is a link row). Returns True if a row was removed."""
        event = await self.session.get(
            EventInterest,
            (event_id, user_id),
        )
        
        if event is None:
            return False

        await self.session.delete(event)
        await self.__flush()

        return True

    async def count_event_interests(self, event_id: UUID) -> int:
        """Return the interest count for one event."""
        ...

    async def count_interests_for_events(self, event_ids: Sequence[UUID]) -> dict[UUID, int]:
        """Return `{event_id: count}` for a whole page of events in one query.

        Use it instead of calling count_event_interests per event (avoids N+1). Events with no
        interest are absent from the dict.
        """
        ...

    # ------------------------------------------------------------------ posts

    async def get_post_by_id(self, post_id: UUID, *, visible_only: bool = True) -> Post | None:
        """Fetch one community post by id.

        By default hidden or removed posts return None; moderators pass `visible_only=False`.
        """
        if not visible_only:
            return
        return await self.session.get(Post, post_id)

    async def list_posts_for_community(
        self, community_id: UUID, *, limit: int = 20, after: Cursor | None = None
    ) -> list[Post]:
        """The community feed: active posts, newest first, keyset-paged (limit + 1 rows returned)."""
        ...

    async def create_post(self, post: Post) -> Post:
        """Add the post and flush, so its `id` and timestamps are filled in."""
        return await self.__create(post)

    async def set_post_status(self, post_id: UUID, status: ContentStatus) -> bool:
        """Moderation: hide, remove or restore a post. Returns False if it does not exist."""
        stmt = (
            update(Post)
            .where(Post.id == post_id)
            .values(status=status)
            .returning(Post.status)
        )
        
        result = await self.session.execute(stmt)
        await self.__flush()
        return result.scalar_one_or_none() is not None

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
                index_elements=[
                    PostLike.post_id,
                    PostLike.user_id,
                ]
            )
            .returning(PostLike.user_id)
        )

        result = await self.session.execute(stmt)
        if result.scalar_one_or_none() is None:
            return False

        await self.session.execute(
            update(Post)
            .where(Post.id == post_id)
            .values(like_count=Post.like_count + 1)
        )
        await self.__flush()
        return True

    async def remove_post_like(self, *, post_id: UUID, user_id: UUID) -> bool:
        """Remove a like and subtract 1 from `Post.like_count`, only if the like existed. Returns
        True if one was removed."""
        post_like = await self.session.get(PostLike, (post_id, user_id))
        if post_like is None:
            return False
        await self.session.delete(post_like)
        await self.session.execute(
            update(Post)
            .where(Post.id == post_id)
            .values(like_count=Post.like_count - 1)
        )
        await self.__flush()
        return True

    # ------------------------------------------------------------------ post comments (+ comment_count)

    async def get_post_comment_by_id(
        self, comment_id: UUID, *, visible_only: bool = True
    ) -> PostComment | None:
        """Fetch one comment by id.

        By default hidden or removed comments return None; moderators pass `visible_only=False`.
        """
        if not visible_only:
            return
        return await self.session.get(PostComment, comment_id)

    async def list_post_comments(
        self, post_id: UUID, *, limit: int = 50, after: Cursor | None = None
    ) -> list[PostComment]:
        """List a post's active comments, oldest first (reading order), keyset-paged (limit + 1 rows
        returned)."""
        ...

    async def create_post_comment(self, comment: PostComment) -> PostComment:
        """Add the comment and add 1 to `Post.comment_count`."""
        return await self.__create(comment)

    async def set_post_comment_status(self, comment_id: UUID, status: ContentStatus) -> bool:
        """Hide, remove or restore a comment. Returns False if it does not exist.

        `comment_count` counts ACTIVE comments, so it changes only when the comment moves into or
        out of 'active' (a repeated removal does not subtract twice). The comment row is locked
        first so two moderators cannot race.
        """
        stmt = (
            update(PostComment)
            .where(PostComment.id == comment_id)
            .values(status=status)
            .returning(PostComment.status)
        )
        
        result = await self.session.execute(stmt)
        await self.__flush()
        return result.scalar_one_or_none() is not None