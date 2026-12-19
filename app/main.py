from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.user import routers as user_routers
from app.api.routes.admin import routers as admin_routers
from app.core.settings import get_settings
from app.db.base import Base
from app.db.session import engine
from app.models.admin import Admin
from app.models.user import User

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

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


@app.get("/docs")
@app.get("/redoc")
@app.get("/openapi.json")
def disable_docs():
    return {"detail": "Not Found"}
