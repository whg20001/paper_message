from fastapi import APIRouter

from app.api.v1.admin.router import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.corrections import router as corrections_router
from app.api.v1.feeds import router as feeds_router
from app.api.v1.papers import router as papers_router
from app.api.v1.subscriptions import router as subscriptions_router
from app.api.v1.system import router as system_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(system_router)
api_router.include_router(auth_router)
api_router.include_router(admin_router)
api_router.include_router(corrections_router)
api_router.include_router(catalog_router)
api_router.include_router(subscriptions_router)
api_router.include_router(feeds_router)
api_router.include_router(papers_router)
