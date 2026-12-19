from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserPublic
from app.services.file_upload_service import upload_profile_image

router = APIRouter(prefix="/users", tags=["users"])


@router.patch("/me", response_model=UserPublic)
def update_my_profile(
    name: str = Form(None),
    phone: str = Form(None),
    profile_image: UploadFile = File(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if name is None and phone is None and profile_image is None:
        raise HTTPException(
            status_code=400,
            detail="Provide at least one profile field or profile image to update",
        )

    if name is not None:
        current_user.name = name
    if phone is not None:
        current_user.phone = phone
    if profile_image is not None:
        current_user.profile_image_url = upload_profile_image(
            profile_image, "users", current_user.id
        )
    db.commit()
    db.refresh(current_user)
    return UserPublic(
        id=current_user.id,
        uuid=str(current_user.uuid) if current_user.uuid is not None else None,
        name=current_user.name,
        email=current_user.email,
        phone=current_user.phone,
        profile_image_url=current_user.profile_image_url,
        role=current_user.role,
        created_at=current_user.created_at,
    )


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
            profile_image_url=u.profile_image_url,
            role=u.role,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.get("/me", response_model=UserPublic)
def get_current_user_route(current_user: User = Depends(get_current_user)):
    return current_user
