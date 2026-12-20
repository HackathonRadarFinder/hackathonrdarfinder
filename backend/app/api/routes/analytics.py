from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.analytics import AnalyticsSummary
from app.schemas.responses import ERROR_RESPONSES
from app.services import analytics_service

v1_router = APIRouter(responses=ERROR_RESPONSES)
router = APIRouter(tags=["Analytics"], responses=ERROR_RESPONSES)


@v1_router.get("", response_model=AnalyticsSummary)
@v1_router.get("/summary", response_model=AnalyticsSummary, include_in_schema=False)
def analytics_summary(db: Session = Depends(get_db)):
    """Public aggregate counts only; no user or contact data."""
    return analytics_service.get_analytics_summary(db)


router.include_router(v1_router, prefix="/analytics")
