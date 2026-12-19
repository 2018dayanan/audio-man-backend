from app.api.routes.admin.admin import router as admin_router
from app.api.routes.admin.user import router as user_admin_router

routers = [admin_router, user_admin_router]
