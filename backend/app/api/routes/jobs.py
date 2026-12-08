"""Public job/internship discovery (JOB-03) and the source-manager ingestion write path (JOB-02).

GET /jobs, /internships           active listings only (first 14 days or until the closing date)
GET /jobs/archive, /internships/archive   expired/closed history, kept separate from active results
GET /jobs/{id}, /internships/{id}         active detail; archived ids are served under /archive/{id}
POST /admin/jobs                  idempotent upsert used by collectors (dedupes, never resets the window)
POST /admin/jobs/{id}/close       mark a listing closed at the source
"""
import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import require_source_manager
from app.core.database import get_db
from app.models.core import AuditLog
from app.schemas.job import (
    InternshipsArchiveParams, JobCreate, JobListParams, JobListResponse, JobResponse, JobsArchiveParams,
    JobsListParams,
)
from app.schemas.responses import DatabaseId, DataResponse, ERROR_RESPONSES
from app.services import job_service
from app.services.database import database_operation


def _build_router(prefix: str, kind: str, tag: str, list_params, archive_params) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=[tag], responses=ERROR_RESPONSES)
    label = job_service.KIND_LABEL[kind]

    # The static /archive paths are declared before /{id} so they are never parsed as an id.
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

    @router.get("/archive/{job_id}", response_model=DataResponse[JobResponse], summary=f"Archived {label.lower()} detail")
    def archived_detail(job_id: DatabaseId, db: Session = Depends(get_db)):
        return {"message": f"Archived {label.lower()} fetched successfully",
                "data": job_service.get_listing(db, kind, job_id, archive=True)}

    @router.get("/{job_id}", response_model=DataResponse[JobResponse], summary=f"Active {label.lower()} detail")
    def detail(job_id: DatabaseId, db: Session = Depends(get_db)):
        return {"message": f"{label} fetched successfully", "data": job_service.get_listing(db, kind, job_id)}

    return router


jobs_router = _build_router("/jobs", "jobs", "Jobs", JobsListParams, JobsArchiveParams)
internships_router = _build_router("/internships", "internships", "Internships", JobListParams,
                                   InternshipsArchiveParams)

admin_router = APIRouter(prefix="/admin/jobs", tags=["Jobs ingestion"], responses=ERROR_RESPONSES)


def _audit(db: Session, actor, action: str, job_id: int, **details):
    db.add(AuditLog(user_id=uuid.UUID(actor.sub), action=action, entity_type="job",
                    details=json.dumps(dict(job_id=job_id, **details))))
    db.commit()


@admin_router.post("", response_model=DataResponse[JobResponse], status_code=201,
                   summary="Create or update a listing (idempotent)")
def ingest(body: JobCreate, response: Response, actor=Depends(require_source_manager),
           db: Session = Depends(get_db)):
    with database_operation(db, "Listing conflicts with an existing record"):
        job, created = job_service.ingest_listing(db, body)
        _audit(db, actor, "job_ingested", job.id, created=created, source=body.source)
        response.status_code = 201 if created else 200
        return {"message": "Listing created successfully" if created else "Listing updated successfully",
                "data": job_service.to_response(job, job_service.utcnow())}


@admin_router.post("/{job_id}/close", response_model=DataResponse[JobResponse], summary="Mark a listing closed")
def close(job_id: DatabaseId, actor=Depends(require_source_manager), db: Session = Depends(get_db)):
    with database_operation(db):
        job = job_service.close_listing(db, job_id)
        _audit(db, actor, "job_closed", job.id)
        return {"message": "Listing closed successfully", "data": job_service.to_response(job, job_service.utcnow())}
