import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.routes.user.audio import _get_owned_record
from app.db.session import get_db
from app.models.user import User
from app.models.chat import ChatConversation, ChatMessage
from app.schemas.ai import (
    AudioAiResult,
    AudioChatRequest,
    AudioChatResponse,
    GeneralChatRequest,
    GeneralChatResponse,
    ChatConversationPublic,
)
from app.services.ai_service import chat_about_audio, general_chat, transcribe_and_summarize

logger = logging.getLogger(__name__)

router = APIRouter(tags=["user-ai"])


def _conversation_for_request(
    db: Session, user_id: int, conversation_id: Optional[int], audio_record_id: Optional[int]
) -> ChatConversation:
    if conversation_id is None:
        conversation = ChatConversation(
            user_id=user_id,
            audio_record_id=audio_record_id,
            title="New chat",
        )
        db.add(conversation)
        db.flush()
        return conversation
    conversation = db.execute(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user_id,
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Chat conversation not found")
    if conversation.audio_record_id != audio_record_id:
        raise HTTPException(status_code=400, detail="Conversation context does not match")
    return conversation


def _save_exchange(db: Session, conversation: ChatConversation, question: str, answer: str) -> None:
    from datetime import datetime

    conversation.updated_at = datetime.utcnow()
    if conversation.title == "New chat":
        conversation.title = question.strip()[:255]
    conversation.messages.extend([
        ChatMessage(role="user", content=question),
        ChatMessage(role="assistant", content=answer),
    ])
    db.commit()
    db.refresh(conversation)


@router.get("/ai/conversations", response_model=list[ChatConversationPublic])
def list_conversations(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    conversations = db.execute(
        select(ChatConversation)
        .where(ChatConversation.user_id == current_user.id)
        .order_by(ChatConversation.updated_at.desc(), ChatConversation.id.desc())
    ).scalars().all()
    return conversations


@router.get("/ai/conversations/{conversation_id}", response_model=ChatConversationPublic)
def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.execute(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Chat conversation not found")
    return conversation


@router.post("/ai/chat", response_model=GeneralChatResponse)
def chat_without_audio(
    request: GeneralChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = _conversation_for_request(db, current_user.id, request.conversation_id, None)
    logger.info(
        "General chat request from user_id=%s history_len=%s question_len=%s",
        current_user.id,
        len(request.history or []),
        len(request.question),
    )
    answer = general_chat(
        request.question,
        [message.model_dump() for message in (request.history or [])],
    )
    logger.info("General chat answered user_id=%s answer_len=%s", current_user.id, len(answer))
    _save_exchange(db, conversation, request.question, answer)
    return GeneralChatResponse(answer=answer, conversation_id=conversation.id)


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
    conversation = _conversation_for_request(
        db, current_user.id, request.conversation_id, record.id
    )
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
    _save_exchange(db, conversation, request.question, answer)
    logger.info(
        "Audio chat answered user_id=%s record_id=%s answer_len=%s",
        current_user.id,
        record_id,
        len(answer),
    )
    return AudioChatResponse(
        audio_record_id=record.id, answer=answer, conversation_id=conversation.id
    )