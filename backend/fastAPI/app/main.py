"""FastAPI application entry point.

Initialises the FastAPI app with database engines and registers
the user and auth API routers under the /api/v1 prefix.
"""

from starlette.datastructures import MutableHeaders

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.engine.db_engine import int_db_engine
from app.core.auth import CurrentUser

from app.modules.identity.user.api.v1.routes.routes import router as user_router
from app.modules.identity.auth.api.v1.routes.routes import router as auth_router
from app.modules.communities.router import router as community_router

app = FastAPI(description="Plus27 API", lifespan=int_db_engine)


@app.get("/health", tags=["health"])
async def health_check():
    """Liveness/health check endpoint."""
    return {"status": "ok"}

origins = [
    "http://localhost",
    "http://localhost:3000",
    "http://localhost:8080",
    "http:172.24.114.156:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(user_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(community_router, prefix="/api/v1")
