"""Version 1 of the public API, mounted at /api/v1."""

from fastapi import APIRouter

from app.modules.admin.router import router as admin_router
from app.modules.applications.router import router as applications_router
from app.modules.auth.router import router as auth_router
from app.modules.automation.router import router as automation_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.health.router import router as health_router
from app.modules.jobs.router import router as jobs_router
from app.modules.matching.router import router as matching_router
from app.modules.notifications.router import router as notifications_router
from app.modules.preferences.router import router as preferences_router
from app.modules.profiles.router import router as profiles_router
from app.modules.resumes.router import router as resumes_router
from app.modules.users.router import router as users_router

API_V1_PREFIX = "/api/v1"

api_v1_router = APIRouter(prefix=API_V1_PREFIX)
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(profiles_router)
api_v1_router.include_router(resumes_router)
api_v1_router.include_router(preferences_router)
api_v1_router.include_router(jobs_router)
api_v1_router.include_router(matching_router)
api_v1_router.include_router(applications_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(automation_router)
api_v1_router.include_router(admin_router)
