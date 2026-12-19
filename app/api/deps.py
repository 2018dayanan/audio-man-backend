from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db as session_dependency
from app.models.user import User
from app.models.admin import Admin
from app.services.auth_service import decode_access_token
from app.core.settings import get_settings

settings = get_settings()

bearer_scheme = HTTPBearer(auto_error=False, scheme_name="BearerAuth")


class AuthenticationError(Exception):
    def __init__(self, message: str):
        self.message = message


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(session_dependency),
) -> User:
    if credentials is None:
        raise AuthenticationError("Authentication token is required. Please provide a Bearer token.")
    token = credentials.credentials
    payload = decode_access_token(token)
    if payload is None or "sub" not in payload:
        raise AuthenticationError("The authentication token is invalid or expired.")
    user = db.execute(
        select(User).where(User.email == payload["sub"])
    ).scalar_one_or_none()
    if (
        user is None
        or user.is_active != 1
        or payload.get("user_id") != user.id
    ):
        raise AuthenticationError("User not found, inactive, or token does not match this account.")
    return user


def get_current_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(session_dependency),
) -> Admin:
    if credentials is None:
        raise AuthenticationError("Authentication token is required. Please provide a Bearer token.")
    token = credentials.credentials
    payload = decode_access_token(token)
    admin_id = payload.get("admin_id") if payload else None
    if admin_id is None:
        raise AuthenticationError("The admin authentication token is invalid or expired.")
    admin = db.get(Admin, admin_id)
    if admin is None or admin.is_active != 1:
        raise AuthenticationError("Admin not found or inactive.")
    return admin


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(session_dependency),
) -> Optional[User]:
    if credentials is None:
        return None
    try:
        token = credentials.credentials
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.algorithm]
        )
        if payload and "sub" in payload:
            user = db.execute(
                select(User).where(User.email == payload["sub"])
            ).scalar_one_or_none()
            return user
    except JWTError:
        return None
    return None
