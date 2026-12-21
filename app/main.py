from contextlib import asynccontextmanager
import json
import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import DBAPIError, OperationalError, SQLAlchemyError
from sqlalchemy import text

from app.api.routes.user import routers as user_routers
from app.api.routes.admin import routers as admin_routers
from app.core.settings import get_settings
from app.db.base import Base
from app.db.session import engine
from app.api.deps import AuthenticationError
from app.models.admin import Admin
from app.models.audio import AudioRecord
from app.models.chat import ChatConversation, ChatMessage
from app.models.user import User

settings = get_settings()

_app_logger = logging.getLogger("app")
if not _app_logger.handlers and not logging.getLogger().handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    _app_logger.addHandler(_handler)
_app_logger.setLevel(logging.INFO)

logger = logging.getLogger("app.http")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    # create_all creates missing tables but does not add columns to existing ones.
    with engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS profile_image_url VARCHAR(2048)")
        )
        connection.execute(
            text("ALTER TABLE admins ADD COLUMN IF NOT EXISTS profile_image_url VARCHAR(2048)")
        )
        connection.execute(text("ALTER TABLE audio_records ADD COLUMN IF NOT EXISTS transcript TEXT"))
        connection.execute(text("ALTER TABLE audio_records ADD COLUMN IF NOT EXISTS summary TEXT"))
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.exception(
            "HTTP %s %s failed after %.0f ms", request.method, request.url.path, elapsed_ms
        )
        raise
    elapsed_ms = (time.perf_counter() - started) * 1000
    level = logging.WARNING if response.status_code >= 400 else logging.INFO
    logger.log(
        level,
        "HTTP %s %s -> %s (%.0f ms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


@app.middleware("http")
async def standardize_json_responses(request: Request, call_next):
    response = await call_next(request)
    # Swagger requires the OpenAPI document to remain unwrapped at the top level.
    if request.url.path == app.openapi_url:
        return response

    content_type = response.headers.get("content-type", "")
    if "application/json" not in content_type:
        return response

    if hasattr(response, "body"):
        body = response.body
    else:
        body = b"".join([chunk async for chunk in response.body_iterator])
    if not body:
        return Response(
            content=body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=content_type,
            background=response.background,
        )

    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return Response(
            content=body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=content_type,
            background=response.background,
        )

    if isinstance(payload, dict) and "status" in payload and "message" in payload:
        envelope = payload
    elif response.status_code >= 400:
        message = payload.get("detail", "Request failed") if isinstance(payload, dict) else "Request failed"
        envelope = {"status": False, "message": message}
        if isinstance(payload, dict) and "errors" in payload:
            envelope["errors"] = payload["errors"]
    else:
        envelope = {"status": True, "message": "Success", "data": payload}

    headers = dict(response.headers)
    headers.pop("content-length", None)
    headers.pop("content-type", None)
    return JSONResponse(
        content=envelope,
        status_code=response.status_code,
        headers=headers,
        background=response.background,
    )


@app.exception_handler(AuthenticationError)
async def authentication_error_handler(_request: Request, exc: AuthenticationError):
    return JSONResponse(
        status_code=401,
        content={"status": False, "message": exc.message},
        headers={"WWW-Authenticate": "Bearer"},
    )


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(_request: Request, exc: SQLAlchemyError):
    # Do not expose SQL, credentials, hostnames, or driver details to clients.
    logger.error("Database request failed (%s)", type(exc).__name__)
    connection_error = isinstance(exc, OperationalError) or (
        isinstance(exc, DBAPIError) and exc.connection_invalidated
    )
    return JSONResponse(
        status_code=503 if connection_error else 500,
        content={
            "status": False,
            "message": (
                "Database is temporarily unavailable. Please retry shortly."
                if connection_error
                else "A database error occurred. Please try again later."
            ),
        },
        headers={"Retry-After": "5"} if connection_error else None,
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for _r in user_routers:
    app.include_router(_r, prefix="/api")

for _r in admin_routers:
    app.include_router(_r, prefix="/api")


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/favicon.ico")
def favicon():
    return {"detail": "Not Found"}


