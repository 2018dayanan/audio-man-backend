from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class AudioAiResult(BaseModel):
    audio_record_id: int
    transcript: str
    summary: str
    language: str = "hi"


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AudioChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: Optional[List[ChatMessage]] = Field(default_factory=list, max_length=12)
    conversation_id: Optional[int] = None


class AudioChatResponse(BaseModel):
    audio_record_id: int
    answer: str
    conversation_id: int


class GeneralChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: Optional[List[ChatMessage]] = Field(default_factory=list, max_length=12)
    conversation_id: Optional[int] = None


class GeneralChatResponse(BaseModel):
    answer: str
    conversation_id: int


class ChatMessagePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class ChatConversationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    audio_record_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessagePublic] = Field(default_factory=list)