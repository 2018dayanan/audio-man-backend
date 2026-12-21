from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.audio import AudioRecord
from app.models.user import User
from app.schemas.audio import AudioRecordPublic
from app.services.file_upload_service import (
    delete_s3_object,
    get_audio_download_url,
    upload_audio_file,
)

router = APIRouter(prefix="/users/me/audio", tags=["user-audio"])


def _audio_response(record: AudioRecord) -> AudioRecordPublic:
    return AudioRecordPublic(
        id=record.id,
        uuid=record.uuid,
        user_id=record.user_id,
        title=record.title,
        description=record.description,
        audio_url=get_audio_download_url(record.s3_key),
        content_type=record.content_type,
        size_bytes=record.size_bytes,
        transcript=record.transcript,
        summary=record.summary,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _get_owned_record(record_id: int, user_id: int, db: Session) -> AudioRecord:
    record = db.execute(
        select(AudioRecord).where(
            AudioRecord.id == record_id,
            AudioRecord.user_id == user_id,
        )
    ).scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="Audio recording not found")
    return record


@router.post("", response_model=AudioRecordPublic, status_code=status.HTTP_201_CREATED)
def create_audio_record(
    title: str = Form(..., min_length=1, max_length=255),
    description: Optional[str] = Form(None),
    audio_file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    title = title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Audio title cannot be blank")
    key, content_type, size_bytes = upload_audio_file(audio_file, current_user.id)
    record = AudioRecord(
        user_id=current_user.id,
        title=title.strip(),
        description=description,
        s3_key=key,
        content_type=content_type,
        size_bytes=size_bytes,
    )
    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        delete_s3_object(key)
        raise
    return _audio_response(record)


@router.get("", response_model=List[AudioRecordPublic])
def list_audio_records(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    records = db.execute(
        select(AudioRecord)
        .where(AudioRecord.user_id == current_user.id)
        .order_by(AudioRecord.created_at.desc())
    ).scalars().all()
    return [_audio_response(record) for record in records]


@router.get("/{record_id}", response_model=AudioRecordPublic)
def get_audio_record(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _audio_response(_get_owned_record(record_id, current_user.id, db))


@router.patch("/{record_id}", response_model=AudioRecordPublic)
def update_audio_record(
    record_id: int,
    title: Optional[str] = Form(None, min_length=1, max_length=255),
    description: Optional[str] = Form(None),
    audio_file: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if title is None and description is None and audio_file is None:
        raise HTTPException(status_code=400, detail="Provide a title, description, or replacement audio file")

    record = _get_owned_record(record_id, current_user.id, db)
    old_key = record.s3_key
    new_key = None
    if audio_file is not None:
        new_key, content_type, size_bytes = upload_audio_file(audio_file, current_user.id)
        record.s3_key = new_key
        record.content_type = content_type
        record.size_bytes = size_bytes
    if title is not None:
        title = title.strip()
        if not title:
            raise HTTPException(status_code=400, detail="Audio title cannot be blank")
        record.title = title
    if description is not None:
        record.description = description

    try:
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        if new_key:
            delete_s3_object(new_key)
        raise
    if new_key:
        delete_s3_object(old_key)
    return _audio_response(record)


@router.delete("/{record_id}", status_code=status.HTTP_200_OK)
def delete_audio_record(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = _get_owned_record(record_id, current_user.id, db)
    delete_s3_object(record.s3_key)
    db.delete(record)
    db.commit()
    return {"message": "Audio recording deleted"}