from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.db.session import get_db
from app.models.admin import Admin
from app.schemas.admin import AdminLogin, AdminPublic, Token
from app.services.auth_service import create_access_token, verify_password
from app.services.file_upload_service import upload_profile_image

router = APIRouter(prefix="/admin", tags=["admin"])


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
def admin_me(current_admin: Admin = Depends(get_current_admin)):
    return AdminPublic(
        id=current_admin.id,
        uuid=str(current_admin.uuid) if current_admin.uuid is not None else None,
        name=current_admin.name,
        email=current_admin.email,
        profile_image_url=current_admin.profile_image_url,
        role=current_admin.role,
        created_at=current_admin.created_at,
    )


@router.patch("/me", response_model=AdminPublic)
def update_admin_profile(
    name: str = Form(None),
    profile_image: UploadFile = File(None),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if name is None and profile_image is None:
        raise HTTPException(
            status_code=400,
            detail="Provide a name or profile image to update",
        )
    if name is not None:
        current_admin.name = name
    if profile_image is not None:
        current_admin.profile_image_url = upload_profile_image(
            profile_image, "admins", current_admin.id
        )
    db.commit()
    db.refresh(current_admin)
    return AdminPublic(
        id=current_admin.id,
        uuid=str(current_admin.uuid) if current_admin.uuid is not None else None,
        name=current_admin.name,
        email=current_admin.email,
        profile_image_url=current_admin.profile_image_url,
        role=current_admin.role,
        created_at=current_admin.created_at,
    )