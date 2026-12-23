"""Public job and internship discovery (JOB-01..JOB-03), mounted by app.api.router under /api/v1.

GET /jobs, /internships                       active listings only (first 14 days or until the closing date)
GET /jobs/archive, /internships/archive       expired/closed history, kept separate from active results
GET /jobs/{id}, /internships/{id}             active detail
GET /jobs/archive/{id}, /internships/archive/{id}   archived detail
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.job import (
    InternshipsArchiveParams, JobListParams, JobListResponse, JobResponse, JobsArchiveParams, JobsListParams,
)
from app.schemas.responses import DataResponse, ERROR_RESPONSES
from app.services import job_service


def _build_router(kind: str, list_params, archive_params) -> APIRouter:
    router = APIRouter(responses=ERROR_RESPONSES)
    label = job_service.KIND_LABEL[kind]

    # The static /archive paths come before /{job_id} so they are never parsed as an id.
    @router.get("", response_model=JobListResponse, summary=f"List active {kind}")
    def list_active(query: Annotated[list_params, Query()], db: Session = Depends(get_db)):
        data, total = job_service.list_listings(db, kind, query)
        return {"message": f"{kind.capitalize()} fetched successfully", "data": data, "total": total,
                "page": query.page, "page_size": query.page_size}

    @router.get("/archive", response_model=JobListResponse, summary=f"List archived {kind}")
    def list_archive(query: Annotated[archive_params, Query()], db: Session = Depends(get_db)):
        data, total = job_service.list_listings(db, kind, query, archive=True)
        return {"message": f"Archived {kind} fetched successfully", "data": data, "total": total,
                "page": query.page, "page_size": query.page_size}

    @router.get("/archive/{job_id}", response_model=DataResponse[JobResponse],
                summary=f"Archived {label.lower()} detail")
    def archived_detail(job_id: UUID, db: Session = Depends(get_db)):
        return {"message": f"Archived {label.lower()} fetched successfully",
                "data": job_service.get_listing(db, kind, job_id, archive=True)}

    @router.get("/{job_id}", response_model=DataResponse[JobResponse], summary=f"Active {label.lower()} detail")
    def detail(job_id: UUID, db: Session = Depends(get_db)):
        return {"message": f"{label} fetched successfully", "data": job_service.get_listing(db, kind, job_id)}

    return router


v1_router = _build_router("jobs", JobsListParams, JobsArchiveParams)
internships_v1_router = _build_router("internships", JobListParams, InternshipsArchiveParams)
