import logging
import mimetypes
import os
import tempfile
import time
from typing import List, Optional

from fastapi import HTTPException, status
from google import genai
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from sqlalchemy.orm import Session

from app.core.settings import get_settings
from app.models.audio import AudioRecord
from app.services.file_upload_service import _s3_client

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a careful Hindi audio assistant. The source recording is usually in Hindi. "
    "Transcribe the spoken audio faithfully in Devanagari Hindi, preserving English words "
    "when the speaker uses them. Write the summary in clear Hindi. Never invent details."
)


def _settings():
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is not configured. Set GEMINI_API_KEY on the server.",
        )
    if not all((settings.s3_bucket_name, settings.aws_access_key_id, settings.aws_secret_access_key)):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audio storage is not configured",
        )
    return settings


def _download_audio(record: AudioRecord, bucket: str) -> str:
    suffix = os.path.splitext(record.s3_key)[1] or ".audio"
    handle = tempfile.NamedTemporaryFile(prefix="audioman-", suffix=suffix, delete=False)
    path = handle.name
    handle.close()
    try:
        _s3_client().download_file(bucket, record.s3_key, path)
        return path
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        logger.exception("Could not download audio for AI processing")
        raise HTTPException(status_code=502, detail="Could not read the stored audio file")


def _file_state_name(file) -> str:
    state = getattr(file, "state", None)
    return (getattr(state, "name", None) or str(state or "")).upper()


def _wait_until_active(client, uploaded, timeout_seconds: int = 120):
    deadline = time.time() + timeout_seconds
    while _file_state_name(uploaded) == "PROCESSING":
        if time.time() >= deadline:
            raise RuntimeError("Gemini file processing timed out")
        time.sleep(2)
        uploaded = client.files.get(name=uploaded.name)
    if _file_state_name(uploaded) == "FAILED":
        raise RuntimeError("Gemini could not process the uploaded audio file")
    return uploaded


def _gemini_audio_content(record: AudioRecord, path: str):
    settings = _settings()
    client = genai.Client(api_key=settings.gemini_api_key)
    mime_type = record.content_type or mimetypes.guess_type(path)[0] or "audio/mp4"
    uploaded = client.files.upload(file=path, config={"mime_type": mime_type})
    uploaded = _wait_until_active(client, uploaded)
    return client, uploaded


def transcribe_and_summarize(record: AudioRecord, db: Session) -> AudioRecord:
    settings = _settings()
    local_path = _download_audio(record, settings.s3_bucket_name)
    gemini_file = None
    try:
        client, gemini_file = _gemini_audio_content(record, local_path)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=[
                SYSTEM_PROMPT
                + "\nReturn exactly two labeled sections in Hindi: TRANSCRIPT: (full transcript) "
                + "and SUMMARY: (concise summary).",
                gemini_file,
            ],
        )
        text = (response.text or "").strip()
        if not text:
            raise RuntimeError("Gemini returned an empty response")
        transcript, summary = _split_transcript_summary(text)
        record.transcript = transcript
        record.summary = summary
        db.commit()
        db.refresh(record)
        return record
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Gemini audio summarization failed for audio record %s", record.id)
        message = str(exc).lower()
        if "corrupted" in message or "malformed" in message or "unable to process input" in message:
            raise HTTPException(
                status_code=422,
                detail=(
                    "This recording file is incomplete or damaged, so it cannot be transcribed. "
                    "Please record the audio again and retry."
                ),
            )
        raise HTTPException(status_code=502, detail="AI could not transcribe or summarize this audio")
    finally:
        if gemini_file is not None:
            try:
                client.files.delete(name=gemini_file.name)
            except Exception:
                logger.warning("Could not remove temporary Gemini file", exc_info=True)
        try:
            os.unlink(local_path)
        except OSError:
            logger.warning("Could not remove temporary audio file")


def _split_transcript_summary(text: str):
    normalized = text.replace("**", "")
    transcript_marker = "TRANSCRIPT:"
    summary_marker = "SUMMARY:"
    lower = normalized.lower()
    transcript_at = lower.find(transcript_marker.lower())
    summary_at = lower.find(summary_marker.lower())
    if transcript_at >= 0 and summary_at > transcript_at:
        transcript = normalized[transcript_at + len(transcript_marker):summary_at].strip()
        summary = normalized[summary_at + len(summary_marker):].strip()
        if transcript and summary:
            return transcript, summary
    # Keep a useful response if the model does not follow section labels exactly.
    return normalized, normalized


def chat_about_audio(
    record: AudioRecord,
    question: str,
    history: Optional[List[dict]] = None,
) -> str:
    settings = _settings()
    if not record.transcript:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Generate a transcript/summary for this recording before chatting about it",
        )
    try:
        model = ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.gemini_api_key,
            temperature=0.2,
        )
        messages = [
            SystemMessage(
                content=(
                    SYSTEM_PROMPT
                    + " Answer the user's question using the transcript and summary below. "
                    + "If the answer is not in the recording, say so clearly.\n\n"
                    + f"Recording title: {record.title}\nSummary:\n{record.summary or ''}\n\n"
                    + f"Transcript:\n{record.transcript}"
                )
            )
        ]
        for item in (history or [])[-12:]:
            role = item.get("role")
            content = item.get("content", "")
            if not isinstance(content, str) or not content.strip():
                continue
            if role == "user":
                messages.append(HumanMessage(content=content[:4000]))
            elif role == "assistant":
                from langchain_core.messages import AIMessage
                messages.append(AIMessage(content=content[:4000]))
        messages.append(HumanMessage(content=question.strip()))
        result = model.invoke(messages)
        answer = result.content
        if isinstance(answer, list):
            answer = "\n".join(
                block.get("text", "") for block in answer if isinstance(block, dict)
            )
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("Gemini returned an empty answer")
        return answer.strip()
    except HTTPException:
        raise
    except Exception:
        logger.exception("Gemini audio chat failed for audio record %s", record.id)
        raise HTTPException(status_code=502, detail="AI chat is temporarily unavailable")


def general_chat(question: str, history: Optional[List[dict]] = None) -> str:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is not configured. Set GEMINI_API_KEY on the server.",
        )
    try:
        model = ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.gemini_api_key,
            temperature=0.5,
        )
        messages = [
            SystemMessage(
                content=(
                    "You are Audi AI, a helpful assistant. Reply in the language used by the user; "
                    "if they write in Hindi, answer in clear natural Hindi. Be accurate, concise, "
                    "and say when you are unsure."
                )
            )
        ]
        for item in (history or [])[-12:]:
            role = item.get("role")
            content = item.get("content", "")
            if not isinstance(content, str) or not content.strip():
                continue
            if role == "user":
                messages.append(HumanMessage(content=content[:4000]))
            elif role == "assistant":
                from langchain_core.messages import AIMessage
                messages.append(AIMessage(content=content[:4000]))
        messages.append(HumanMessage(content=question.strip()))
        result = model.invoke(messages)
        answer = result.content
        if isinstance(answer, list):
            answer = "\n".join(
                block.get("text", "") for block in answer if isinstance(block, dict)
            )
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("Gemini returned an empty answer")
        return answer.strip()
    except HTTPException:
        raise
    except Exception:
        logger.exception("Gemini general chat failed")
        raise HTTPException(status_code=502, detail="AI chat is temporarily unavailable")