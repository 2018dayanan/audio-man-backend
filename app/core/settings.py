import os
from functools import lru_cache
from typing import Optional


def _env_var(name: str, default: Optional[str] = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise ValueError(f"Missing env var: {name}")
    return value


_BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
_ENV_PATH = os.path.join(_BASE_DIR, ".env")

if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH, "r", encoding="utf-8") as _env_file:
        for _line in _env_file:
            _line = _line.strip()
            if not _line or _line.startswith("#") or _line.startswith("'"):
                continue
            if "=" in _line:
                _key, _value = _line.split("=", 1)
                _key = _key.strip().strip('"').strip("'")
                _value = _value.strip().strip('"').strip("'")
                os.environ.setdefault(_key, _value)
                if _key == "DATABASE_URL" and _value.startswith("postgres://"):
                    os.environ["DATABASE_URL"] = _value.replace("postgres://", "postgresql+psycopg2://", 1)


class Settings:
    app_name: str = "audio-backend"
    debug: bool = False
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 10000
    database_url: str
    aws_access_key_id: Optional[str]
    aws_secret_access_key: Optional[str]
    s3_bucket_name: Optional[str]
    aws_region: Optional[str]
    gemini_api_key: Optional[str]
    gemini_model: str = "gemini-3.5-flash-lite"

    def __init__(self) -> None:
        self.app_name = os.environ.get("APP_NAME", self.app_name)
        self.debug = os.environ.get("DEBUG", "false").lower() in {"1", "true", "yes", "on"}
        self.secret_key = _env_var("SECRET_KEY")
        self.algorithm = os.environ.get("ALGORITHM", self.algorithm)
        self.access_token_expire_minutes = int(
            os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", str(self.access_token_expire_minutes))
        )
        self.database_url = _env_var("DATABASE_URL")
        if self.database_url.startswith("postgres://"):
            self.database_url = self.database_url.replace("postgres://", "postgresql+psycopg2://", 1)
        self.aws_access_key_id = (
            os.environ.get("AWS_ACCESS_KEY_ID")
            or os.environ.get("ACCESS_KEY_ID")
        )
        self.aws_secret_access_key = (
            os.environ.get("AWS_SECRET_ACCESS_KEY")
            or os.environ.get("SECRT_ACCESS_KEY")
            or os.environ.get("SECRET_ACCESS_KEY")
        )
        self.s3_bucket_name = os.environ.get("S3_BUCKET_NAME")
        self.aws_region = os.environ.get("AWS_REGION")
        self.gemini_api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.gemini_model = os.environ.get("GEMINI_MODEL", self.gemini_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
