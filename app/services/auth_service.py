import hashlib
import hmac
from datetime import timedelta
from typing import Optional

from jose import JWTError, jwt

from app.core.settings import get_settings

settings = get_settings()


def hash_password(password: str, salt: str = "audio-backend-salt") -> str:
    digest = hmac.new(
        salt.encode(), password.encode(), hashlib.sha256
    ).digest()
    return hashlib.sha256(digest).hexdigest()


def verify_password(plain_password: str, hashed_password: str, salt: str = "audio-backend-salt") -> bool:
    return hmac.compare_digest(
        hash_password(plain_password, salt), hashed_password
    )


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None, role: Optional[str] = None) -> str:
    to_encode = data.copy()
    if role is not None:
        to_encode["role"] = role
    if expires_delta is not None:
        expire = timedelta(minutes=settings.access_token_expire_minutes) + expires_delta
    else:
        expire = timedelta(minutes=settings.access_token_expire_minutes)
    from datetime import datetime as _dt
    expire_dt = _dt.utcnow() + expire
    to_encode.update({"exp": expire_dt})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.algorithm]
        )
        return payload
    except JWTError:
        return None
