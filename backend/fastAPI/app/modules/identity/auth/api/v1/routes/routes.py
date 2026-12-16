"""Auth API route definitions.

Registers /me, /token, /refresh, and /logout endpoints under /auth.
"""

from fastapi import APIRouter, status

from ..endpoints import endpoints
from app.core.route_guard import public_route

router = APIRouter(prefix="/auth", tags=["Authentication"])

router.add_api_route(
    "/me",
    endpoints.get_me,
    methods=["GET"],
    status_code=status.HTTP_200_OK,
    **public_route(throttle_scope="auth.me"),
)

router.add_api_route(
    "/token",
    endpoints.login_for_access_token,
    status_code=status.HTTP_201_CREATED,
    methods=["POST"],
)

router.add_api_route(
    "/refresh",
    endpoints.refresh_token,
    methods=["POST"],
    status_code=status.HTTP_200_OK,
    **public_route(throttle_scope="auth.refresh"),
)

router.add_api_route(
    "/logout",
    endpoints.logout,
    status_code=status.HTTP_200_OK,
    methods=["DELETE"],
)
