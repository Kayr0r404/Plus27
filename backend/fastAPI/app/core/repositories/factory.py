"""User repository factory.

Returns the appropriate repository implementation (MongoDB or PostgreSQL)
based on the USER_DB_PROVIDER setting.
"""

from app.core.config import settings
from app.modules.identity.mongo_user_repository import MongoUserRepository


def get_user_repository():
    backend = (settings.user_db_provider).lower()
    if backend == "mongo":
        return MongoUserRepository()
    if backend in {"supabase", "postgres"}:
        # Postgres user repository is not implemented in this repo yet.
        raise NotImplementedError("Postgres user repository is not implemented. Set USER_DB_PROVIDER=mongo.")
    raise ValueError(f"Unsupported USER_DB_PROVIDER '{backend.upper()}'")
