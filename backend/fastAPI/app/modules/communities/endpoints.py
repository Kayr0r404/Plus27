from fastapi import Cookie, HTTPException, Request, status


from app.core.engine.postgres import get_session
from app.modules.communities.repository import CommunityRepository

community_repository = CommunityRepository(get_session())

class Community:
    @staticmethod
    async def get_all_communities():
        return await community_repository.list_communities()

class Group:
    ...

class Events:
    ...

class Post:
    ... 