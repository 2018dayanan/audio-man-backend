import logging
import mimetypes
import uuid

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, UploadFile, status

from app.core.settings import get_settings

logger = logging.getLogger(__name__)
MAX_IMAGE_SIZE = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_AUDIO_SIZE = 100 * 1024 * 1024
ALLOWED_AUDIO_TYPES = {
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/wave",
    "audio/mp4", "audio/x-m4a", "audio/aac", "audio/ogg", "audio/opus",
    "audio/flac", "audio/webm",
}


def _s3_client():
    settings = get_settings()
    if not all(
        (
            settings.aws_access_key_id,
            settings.aws_secret_access_key,
            settings.s3_bucket_name,
            settings.aws_region,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="File upload storage is not configured",
        )
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
    )


def upload_profile_image(file: UploadFile, owner_type: str, owner_id: int) -> str:
    settings = get_settings()
    if not all(
        (
            settings.aws_access_key_id,
            settings.aws_secret_access_key,
            settings.s3_bucket_name,
            settings.aws_region,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="File upload storage is not configured",
        )

    file.file.seek(0)
    header = file.file.read(16)
    file.file.seek(0)
    signatures = {
        "image/jpeg": header.startswith(b"\xff\xd8\xff"),
        "image/png": header.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/gif": header.startswith((b"GIF87a", b"GIF89a")),
        "image/webp": header.startswith(b"RIFF") and header[8:12] == b"WEBP",
    }
    content_type = file.content_type or mimetypes.guess_type(file.filename or "")[0]
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Upload a JPEG, PNG, WebP, or GIF image",
        )
    if not signatures.get(content_type, False):
        raise HTTPException(status_code=400, detail="Uploaded file content is not a valid image")

    contents = file.file.read(MAX_IMAGE_SIZE + 1)
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty")
    if len(contents) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Profile images must be 5 MB or smaller")

    extension = mimetypes.guess_extension(content_type) or ".img"
    key = f"profiles/{owner_type}/{owner_id}/{uuid.uuid4().hex}{extension}"
    try:
        client = _s3_client()
        client.put_object(
            Bucket=settings.s3_bucket_name,
            Key=key,
            Body=contents,
            ContentType=content_type,
            CacheControl="public, max-age=31536000, immutable",
        )
    except (BotoCoreError, ClientError):
        logger.exception("S3 profile image upload failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not upload profile image",
        )

    return (
        f"https://{settings.s3_bucket_name}.s3.{settings.aws_region}"
        f".amazonaws.com/{key}"
    )


def upload_audio_file(file: UploadFile, user_id: int):
    settings = get_settings()
    content_type = (file.content_type or "").lower().split(";", 1)[0].strip()
    if content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(status_code=400, detail="Upload a supported audio file")

    file.file.seek(0)
    header = file.file.read(16)
    file.file.seek(0)
    signatures = {
        "audio/mpeg": header.startswith(b"ID3") or header.startswith(b"\xff\xfb") or header.startswith(b"\xff\xf3") or header.startswith(b"\xff\xf2"),
        "audio/mp3": header.startswith(b"ID3") or header.startswith(b"\xff\xfb") or header.startswith(b"\xff\xf3") or header.startswith(b"\xff\xf2"),
        "audio/wav": header.startswith(b"RIFF") and header[8:12] == b"WAVE",
        "audio/x-wav": header.startswith(b"RIFF") and header[8:12] == b"WAVE",
        "audio/wave": header.startswith(b"RIFF") and header[8:12] == b"WAVE",
        "audio/mp4": header[4:8] == b"ftyp",
        "audio/x-m4a": header[4:8] == b"ftyp",
        "audio/aac": header.startswith(b"\xff\xf1") or header.startswith(b"\xff\xf9"),
        "audio/ogg": header.startswith(b"OggS"),
        "audio/opus": header.startswith(b"OggS"),
        "audio/flac": header.startswith(b"fLaC"),
        "audio/webm": header.startswith(b"\x1a\x45\xdf\xa3"),
    }
    if not signatures.get(content_type, False):
        raise HTTPException(status_code=400, detail="Uploaded file content does not match its audio type")

    contents = file.file.read(MAX_AUDIO_SIZE + 1)
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded audio file is empty")
    if len(contents) > MAX_AUDIO_SIZE:
        raise HTTPException(status_code=413, detail="Audio files must be 100 MB or smaller")

    extension = mimetypes.guess_extension(content_type) or ".audio"
    key = f"audio/users/{user_id}/{uuid.uuid4().hex}{extension}"
    try:
        client = _s3_client()
        client.put_object(
            Bucket=settings.s3_bucket_name,
            Key=key,
            Body=contents,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
    except (BotoCoreError, ClientError):
        logger.exception("S3 audio upload failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not upload audio file",
        )
    return key, content_type, len(contents)


def get_audio_download_url(key: str) -> str:
    settings = get_settings()
    try:
        return _s3_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket_name, "Key": key},
            ExpiresIn=900,
        )
    except (BotoCoreError, ClientError):
        logger.exception("Could not create presigned audio URL")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not create audio download URL",
        )


def delete_s3_object(key: str) -> None:
    settings = get_settings()
    try:
        _s3_client().delete_object(Bucket=settings.s3_bucket_name, Key=key)
    except (BotoCoreError, ClientError):
        logger.exception("S3 object deletion failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not delete stored audio file",
        )