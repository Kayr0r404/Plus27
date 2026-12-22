from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.basemodel import Base, CreatedAt, UUIDPk

class User(CreatedAt, UUIDPk, Base):
    __tablename__ = 'users'
    
    slug: Mapped[str] = mapped_column(unique=True, index=True)
    email: Mapped[str] = mapped_column(unique=True, index=True)    
    