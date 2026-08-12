from fastapi import APIRouter

from app.api.v1.admin.corrections import router as corrections_router
from app.api.v1.admin.failures import router as failures_router
from app.api.v1.admin.source_watches import router as source_watches_router

router = APIRouter(prefix="/admin", tags=["admin"])
router.include_router(source_watches_router)
router.include_router(failures_router)
router.include_router(corrections_router)
