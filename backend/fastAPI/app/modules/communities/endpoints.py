from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.engine.postgres import get_session
from app.modules.communities.repository import CommunityRepository


async def get_community_repository(
    session: AsyncSession = Depends(get_session),
) -> CommunityRepository:
    return CommunityRepository(session)


class Community:
    @staticmethod
    async def get_all_communities(
        community_repository: CommunityRepository = Depends(get_community_repository),
    ):
        return await community_repository.list_communities()


class Group:
    ...


class Events:
    ...


class Post:
    ... 