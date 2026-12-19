from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.services.auth_service import hash_password

DEFAULT_ROLES = {"user", "admin"}


def seed_user(
    db: Session,
    *,
    name: Optional[str] = None,
    email: str,
    phone: Optional[str] = None,
    password: str,
    role: str = "user",
    overwrite: bool = False,
) -> User:
    if role not in DEFAULT_ROLES:
        role = "user"

    existing = db.execute(
        select(User).where(User.email == email)
    ).scalar_one_or_none()

    if existing is not None and not overwrite:
        return existing

    password_hash = hash_password(password)

    if existing is not None and overwrite:
        existing.name = name
        existing.phone = phone
        existing.password_hash = password_hash
        existing.role = role
        db.commit()
        db.refresh(existing)
        return existing

    user = User(
        name=name,
        email=email,
        phone=phone,
        password_hash=password_hash,
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
