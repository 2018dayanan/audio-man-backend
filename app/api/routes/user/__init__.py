from app.api.routes.user.auth import router as auth_router
from app.api.routes.user.user import router as user_router
from app.api.routes.user.audio import router as audio_router
from app.api.routes.user.ai import router as ai_router, audio_router as audio_ai_router

routers = [auth_router, user_router, audio_router, ai_router, audio_ai_router]
