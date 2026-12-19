from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.admin import Admin
from app.schemas.admin import AdminLogin, AdminPublic, Token
from app.services.auth_service import create_access_token, verify_password

router = APIRouter(prefix="/admin", tags=["admin"])


def _dummy_dep() -> Any:
    return None


@router.post("/login", response_model=Token)
def admin_login(login_in: AdminLogin, db: Session = Depends(get_db)):
    admin = db.execute(
        select(Admin).where(Admin.email == login_in.email)
    ).scalar_one_or_none()
    if admin is None or not verify_password(login_in.password, admin.hash_pass):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect admin email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if admin.is_active != 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin is not active",
        )
    access_token = create_access_token(
        data={"sub": admin.email, "admin_id": admin.id, "role": admin.role},
    )
    return Token(access_token=access_token)


@router.get("/me", response_model=AdminPublic)
def admin_me(_guard: Any = Depends(_dummy_dep)):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="admin auth dependency not wired yet",
    )
