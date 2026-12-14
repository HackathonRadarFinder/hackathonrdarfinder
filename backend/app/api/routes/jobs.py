from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.job import FresherJob

router = APIRouter(prefix="/jobs", tags=["Jobs"])


class FresherJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company: str
    location: str
    apply_url: str
    canonical_url: str
    source: str
    is_senior_override: bool
    is_archived: bool


@router.get("", response_model=list[FresherJobOut])
def list_fresher_jobs(
    limit: int = Query(default=50, ge=1, le=200),
    include_archived: bool = False,
    db: Session = Depends(get_db),
):
    query = db.query(FresherJob)
    if not include_archived:
        query = query.filter(FresherJob.is_archived.is_(False))
    return query.order_by(FresherJob.id.desc()).limit(limit).all()
