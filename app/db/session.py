from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.settings import get_settings

settings = get_settings()

engine_options = {
    # Recover from server/network idle disconnects instead of handing a stale
    # pooled connection to whichever endpoint receives the next request.
    "pool_pre_ping": True,
    "pool_recycle": 1800,
    "pool_timeout": 10,
}

if settings.database_url.startswith("postgresql"):
    # Bound initial connection and socket waits so an unavailable database
    # cannot leave API requests hanging for minutes.
    engine_options["connect_args"] = {
        "connect_timeout": 10,
        "options": "-c statement_timeout=30000 -c lock_timeout=10000",
    }

engine = create_engine(settings.database_url, **engine_options)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
