from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserPublic

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserPublic])
def list_users(
    db: Session = Depends(get_db),
):
    users = db.execute(select(User)).scalars().all()
    return [
        UserPublic(
            id=u.id,
            uuid=str(u.uuid) if u.uuid is not None else None,
            name=u.name,
            email=u.email,
            phone=u.phone,
            role=u.role,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.get("/me", response_model=UserPublic)
def get_current_user_route(
    db: Session = Depends(get_db),
):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="current user dependency not wired yet",
    )
