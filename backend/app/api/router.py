<<<<<<< HEAD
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
=======
from importlib import import_module

from fastapi import APIRouter

from app.api.routes import (
    account,
    admin,
    analytics,
    auth,
    dataset_import,
    discovery,
    duplicate_review,
    events,
    health,
    institutions,
    investors,
    notifications,
    organizations,
    personalized,
    predictions,
    release_admin,
)
from app.schemas.responses import ERROR_RESPONSES


def _optional_v1_router(module_name: str) -> APIRouter:
    module_path = f"app.api.routes.{module_name}"
    try:
        module = import_module(module_path)
    except ModuleNotFoundError as exc:
        if exc.name != module_path:
            raise
        return APIRouter()

    router = getattr(module, "v1_router", None)
    if not isinstance(router, APIRouter):
        raise TypeError(f"{module_path} must export an APIRouter named v1_router")
    return router


api_router = APIRouter(responses=ERROR_RESPONSES)

api_router.include_router(health.router, tags=["Health"])
api_router.include_router(events.v1_router, prefix="/hackathons", tags=["Hackathons"])
api_router.include_router(discovery.v1_event_discovery_router, prefix="/hackathons", tags=["Hackathons"])
api_router.include_router(investors.v1_router, prefix="/investors", tags=["Investors"])
api_router.include_router(institutions.v1_colleges_router, prefix="/colleges", tags=["Colleges"])
api_router.include_router(account.v1_router, prefix="/users", tags=["Users"])
api_router.include_router(personalized.v1_router, prefix="/users", tags=["Users"])
api_router.include_router(auth.v1_router, prefix="/auth", tags=["Authentication & RBAC"])
api_router.include_router(organizations.v1_router, prefix="/organizations", tags=["Organizations"])
api_router.include_router(predictions.v1_router, prefix="/predictions", tags=["Predictions"])
api_router.include_router(notifications.v1_router, prefix="/notifications", tags=["Notifications"])
api_router.include_router(analytics.v1_router, prefix="/analytics", tags=["Analytics"])
api_router.include_router(admin.v1_router, prefix="/admin", tags=["Admin"])
api_router.include_router(release_admin.v1_router, prefix="/admin", tags=["Admin operations"])
api_router.include_router(duplicate_review.v1_router, prefix="/admin", tags=["Duplicate review"])
api_router.include_router(dataset_import.v1_ingestion_router, prefix="/admin/ingestion", tags=["Admin ingestion"])
api_router.include_router(discovery.v1_ingestion_router, prefix="/admin/ingestion", tags=["Admin ingestion"])
api_router.include_router(institutions.v1_ingestion_router, prefix="/admin/ingestion", tags=["Admin ingestion"])
api_router.include_router(_optional_v1_router("jobs"), prefix="/jobs", tags=["Jobs"])
api_router.include_router(_optional_v1_router("internships"), prefix="/internships", tags=["Internships"])
api_router.include_router(_optional_v1_router("search"), prefix="/search", tags=["Search"])
>>>>>>> origin/develop
