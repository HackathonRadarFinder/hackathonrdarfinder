from fastapi import APIRouter

from app.api.routes.health import router as health_router
from app.api.routes import jobs as jobs_routes


api_router = APIRouter()

api_router.include_router(
    health_router,
    tags=["Health"],
)
api_router.include_router(jobs_routes.jobs_router)
api_router.include_router(jobs_routes.internships_router)
api_router.include_router(jobs_routes.admin_router)
