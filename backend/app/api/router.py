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
