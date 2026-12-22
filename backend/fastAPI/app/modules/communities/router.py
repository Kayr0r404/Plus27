from fastapi import APIRouter, status

from app.modules.communities.endpoints import Community

router = APIRouter(prefix='/community', tags=["Community"])

router.add_api_route(
    "/communities",
    Community.get_all_communities,
    status_code=status.HTTP_200_OK,
    methods=["GET"]
)
