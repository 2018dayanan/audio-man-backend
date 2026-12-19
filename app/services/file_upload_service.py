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
        client = boto3.client(
            "s3",
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )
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