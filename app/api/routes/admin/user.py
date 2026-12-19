from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserPublic

router = APIRouter(prefix="/users", tags=["admin-users"], include_in_schema=False)


@router.get("", response_model=list[UserPublic])
def admin_list_users(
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
            profile_image_url=u.profile_image_url,
            role=u.role,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.get("/{user_id}", response_model=UserPublic)
def admin_get_user(
    user_id: int,
    db: Session = Depends(get_db),
):
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return UserPublic(
        id=user.id,
        uuid=str(user.uuid) if user.uuid is not None else None,
        name=user.name,
        email=user.email,
        phone=user.phone,
        profile_image_url=user.profile_image_url,
        role=user.role,
        created_at=user.created_at,
    )
