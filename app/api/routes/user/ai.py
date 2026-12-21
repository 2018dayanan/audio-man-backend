import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.routes.user.audio import _get_owned_record
from app.db.session import get_db
from app.models.user import User
from app.schemas.ai import (
    AudioAiResult,
    AudioChatRequest,
    AudioChatResponse,
    GeneralChatRequest,
    GeneralChatResponse,
)
from app.services.ai_service import chat_about_audio, general_chat, transcribe_and_summarize

logger = logging.getLogger(__name__)

router = APIRouter(tags=["user-ai"])


@router.post("/ai/chat", response_model=GeneralChatResponse)
def chat_without_audio(
    request: GeneralChatRequest,
    _current_user: User = Depends(get_current_user),
):
    logger.info(
        "General chat request from user_id=%s history_len=%s question_len=%s",
        _current_user.id,
        len(request.history or []),
        len(request.question),
    )
    answer = general_chat(
        request.question,
        [message.model_dump() for message in (request.history or [])],
    )
    logger.info("General chat answered user_id=%s answer_len=%s", _current_user.id, len(answer))
    return GeneralChatResponse(answer=answer)


audio_router = APIRouter(prefix="/users/me/audio", tags=["user-audio-ai"])


@audio_router.post("/{record_id}/summarize", response_model=AudioAiResult)
def summarize_audio(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = _get_owned_record(record_id, current_user.id, db)
    record = transcribe_and_summarize(record, db)
    return AudioAiResult(
        audio_record_id=record.id,
        transcript=record.transcript or "",
        summary=record.summary or "",
    )


@audio_router.post("/{record_id}/chat", response_model=AudioChatResponse)
def chat_with_audio(
    record_id: int,
    request: AudioChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = _get_owned_record(record_id, current_user.id, db)
    logger.info(
        "Audio chat request user_id=%s record_id=%s history_len=%s question_len=%s",
        current_user.id,
        record_id,
        len(request.history or []),
        len(request.question),
    )
    answer = chat_about_audio(
        record,
        request.question,
        [message.model_dump() for message in (request.history or [])],
    )
    logger.info(
        "Audio chat answered user_id=%s record_id=%s answer_len=%s",
        current_user.id,
        record_id,
        len(answer),
    )
    return AudioChatResponse(audio_record_id=record.id, answer=answer)