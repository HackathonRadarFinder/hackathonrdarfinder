"""Protected registry controls; public event history has no operational secrets."""

from datetime import datetime, timezone
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_source_manager
from app.core.database import get_db
from app.models.core import Source, EventVersion, AuditLog
from app.models.discovery import (
    DiscoverySource,
    DiscoveryRun,
    DiscoveryEvidence,
)
from app.schemas.discovery import SourcePolicy
from app.schemas.responses import DatabaseId
from app.services.database import database_operation
from app.services.discovery_service import register_source
from app.services.event_service import get_event


# Versioned ingestion and event discovery routers
v1_ingestion_router = APIRouter()
v1_event_discovery_router = APIRouter()

# Legacy router compatibility
router = APIRouter(tags=["Discovery"])


# ---------------------------------------------------------
# 1. List discovery sources
# GET /api/v1/admin/ingestion/sources
# ---------------------------------------------------------

@v1_ingestion_router.get(
    "/sources",
    dependencies=[Depends(require_source_manager)],
)
def sources(db: Session = Depends(get_db)):
    with database_operation(db):
        rows = db.scalars(
            select(DiscoverySource).order_by(DiscoverySource.key)
        ).all()

        return {
            "data": [
                {
                    "key": row.key,
                    "source_id": row.source_id,
                    "config": row.config,
                    "enabled": row.enabled,
                    "interval_seconds": row.interval_seconds,
                    "next_run_at": row.next_run_at,
                }
                for row in rows
            ]
        }


# ---------------------------------------------------------
# 2. Configure discovery source
# PUT /api/v1/admin/ingestion/sources
# ---------------------------------------------------------

@v1_ingestion_router.put("/sources")
def configure_source(
    body: SourcePolicy,
    actor=Depends(require_source_manager),
    db: Session = Depends(get_db),
):
    with database_operation(db):
        try:
            row = register_source(
                db,
                body,
                datetime.now(timezone.utc),
                commit=False,
            )
        except ValueError:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail="Source must match a verified institution event URL",
            ) from None

        db.add(
            AuditLog(
                user_id=uuid.UUID(actor.sub),
                action="discovery_source_configured",
                entity_type="source",
                entity_id=row.source_id,
                details=json.dumps(body.model_dump(mode="json")),
            )
        )

        db.commit()

        return {
            "key": row.key,
            "enabled": row.enabled,
            "network_started": False,
        }


# ---------------------------------------------------------
# 3. Discovery run history
# GET /api/v1/admin/ingestion/runs
# ---------------------------------------------------------

@v1_ingestion_router.get(
    "/runs",
    dependencies=[Depends(require_source_manager)],
)
def runs(db: Session = Depends(get_db)):
    with database_operation(db):
        rows = db.execute(
            select(DiscoveryRun, DiscoverySource.key)
            .join(
                DiscoverySource,
                DiscoverySource.source_id == DiscoveryRun.source_id,
            )
            .order_by(
                DiscoveryRun.started_at.desc(),
                DiscoveryRun.id,
            )
            .limit(100)
        ).all()

        return {
            "data": [
                {
                    "id": row.id,
                    "source_id": row.source_id,
                    "source_key": key,
                    "status": row.status,
                    "started_at": row.started_at,
                    "finished_at": row.finished_at,
                    "error_code": row.error_code,
                    "metrics": row.metrics,
                }
                for row, key in rows
            ]
        }


# ---------------------------------------------------------
# 4. Ingestion statistics
# GET /api/v1/admin/ingestion/stats
# ---------------------------------------------------------

@v1_ingestion_router.get(
    "/stats",
    dependencies=[Depends(require_source_manager)],
)
def ingestion_stats(db: Session = Depends(get_db)):
    with database_operation(db):

        # Total registered sources
        total_sources = db.scalar(
            select(func.count()).select_from(DiscoverySource)
        ) or 0

        # Enabled sources
        active_sources = db.scalar(
            select(func.count())
            .select_from(DiscoverySource)
            .where(DiscoverySource.enabled.is_(True))
        ) or 0

        # Total ingestion runs
        total_runs = db.scalar(
            select(func.count()).select_from(DiscoveryRun)
        ) or 0

        # Total collected evidence
        total_evidence = db.scalar(
            select(func.count()).select_from(DiscoveryEvidence)
        ) or 0

        # Run counts by status
        statuses = {}

        for status in [
            "success",
            "failed",
            "paused",
            "running",
            "interrupted",
        ]:
            statuses[status] = db.scalar(
                select(func.count())
                .select_from(DiscoveryRun)
                .where(DiscoveryRun.status == status)
            ) or 0

        # Latest 10 ingestion runs
        recent_runs = db.scalars(
            select(DiscoveryRun)
            .order_by(DiscoveryRun.started_at.desc())
            .limit(10)
        ).all()

        return {
            "total_sources": total_sources,
            "active_sources": active_sources,
            "total_runs": total_runs,
            "run_status_counts": statuses,
            "total_evidence": total_evidence,
            "recent_runs": [
                {
                    "id": str(run.id),
                    "source_id": str(run.source_id),
                    "status": run.status,
                    "started_at": run.started_at,
                    "finished_at": run.finished_at,
                    "error_code": run.error_code,
                    "metrics": run.metrics,
                }
                for run in recent_runs
            ],
        }


# ---------------------------------------------------------
# 5. Public event discovery history
# GET /api/v1/hackathons/{event_id}/discovery
# ---------------------------------------------------------

@v1_event_discovery_router.get("/{event_id}/discovery")
def event_discovery(
    event_id: DatabaseId,
    db: Session = Depends(get_db),
):
    get_event(db, event_id)

    with database_operation(db):
        evidence = db.execute(
            select(DiscoveryEvidence, Source.name)
            .join(
                Source,
                DiscoveryEvidence.source_id == Source.id,
            )
            .where(DiscoveryEvidence.hackathon_id == event_id)
            .order_by(
                DiscoveryEvidence.observed_at.desc(),
                DiscoveryEvidence.id,
            )
            .limit(20)
        ).all()

        versions = db.scalars(
            select(EventVersion)
            .where(
                EventVersion.hackathon_id == event_id,
                EventVersion.snapshot.is_not(None),
            )
            .order_by(EventVersion.version_number.desc())
            .limit(20)
        ).all()

        return {
            "data": {
                "evidence": [
                    {
                        "source": name,
                        "document_url": row.document_url,
                        "observed_at": row.observed_at,
                        "checksum": row.checksum,
                        "adapter_version": row.adapter_version,
                    }
                    for row, name in evidence
                ],
                "versions": [
                    {
                        "version": row.version_number,
                        "observed_at": row.created_at,
                        "snapshot": row.snapshot,
                        "changed_fields": (row.changes or {}).get(
                            "fields", []
                        ),
                    }
                    for row in versions
                    if isinstance(row.snapshot, dict)
                ],
            }
        }


# ---------------------------------------------------------
# Legacy router registrations
# ---------------------------------------------------------

router.include_router(
    v1_ingestion_router,
    prefix="/admin/discovery",
)

router.include_router(
    v1_event_discovery_router,
    prefix="/events",
)