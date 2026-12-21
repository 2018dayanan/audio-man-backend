from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class AudioRecordUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None


class AudioRecordPublic(BaseModel):
    id: int
    uuid: str
    user_id: int
    title: str
    description: Optional[str] = None
    audio_url: str
    content_type: str
    size_bytes: int
    transcript: Optional[str] = None
    summary: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True