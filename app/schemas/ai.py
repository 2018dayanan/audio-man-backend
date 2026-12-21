from typing import List, Literal, Optional

from pydantic import BaseModel, Field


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


class AudioChatResponse(BaseModel):
    audio_record_id: int
    answer: str


class GeneralChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: Optional[List[ChatMessage]] = Field(default_factory=list, max_length=12)


class GeneralChatResponse(BaseModel):
    answer: str