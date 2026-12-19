from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr


class AdminLogin(BaseModel):
    email: EmailStr
    password: str


class AdminProfileUpdate(BaseModel):
    name: Optional[str] = None


class AdminPublic(BaseModel):
    id: int
    uuid: Optional[str] = None
    name: Optional[str] = None
    email: EmailStr
    profile_image_url: Optional[str] = None
    role: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class AdminInDB(BaseModel):
    id: int
    uuid: Optional[str] = None
    name: Optional[str] = None
    email: EmailStr
    hash_pass: str
    role: str
    is_active: bool
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
