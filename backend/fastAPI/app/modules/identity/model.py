
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Enum as SAEnum, String, text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime

from app.core.models.basemodel import Base, Timestamps, UUIDPk

class UserRole(StrEnum):
    member = "member"
    moderator = "moderator"
    admin = "admin"

class User(UUIDPk, Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("username::text ~ '^[a-z0-9_]{3,30}$'", name="username_format"),
        CheckConstraint(
            "(deleted_at IS NULL AND num_nulls(email, username, password_hash, first_name, last_name) = 0) OR "
            "(deleted_at IS NOT NULL AND num_nonnulls(email, username, password_hash, first_name, last_name) = 0)",
            name="live_or_erased",
        ),
    )

    # nullable at the DB level so an erased account can blank them; the check above enforces
    # that a LIVE account has all of them.
    email: Mapped[str | None] = mapped_column(CITEXT, unique=True)
    username: Mapped[str | None] = mapped_column(CITEXT, unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    first_name: Mapped[str | None] = mapped_column(String(64))
    last_name: Mapped[str | None] = mapped_column(String(64))
    avatar_url: Mapped[str | None] = mapped_column(String(500))

    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, native_enum=False, create_constraint=True, length=20),
        default=UserRole.member, server_default="member",
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))