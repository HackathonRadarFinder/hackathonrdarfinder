"""Public listing issue reports and admin report retrieval."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.database import get_db

from app.models.hackathon import Hackathon
from app.models.institution import Institution
from app.models.investor import Investor
from app.models.issue_report import IssueReport
from app.models.issue_report_source import IssueReportSource
from app.models.discovery import DiscoveryEvent, DiscoverySource

from app.schemas.issue_report import (
    IssueReportCreate,
    IssueReportResponse,
    IssueReportCreatedResponse,
)
from app.schemas.responses import DataResponse, ERROR_RESPONSES


v1_router = APIRouter(responses=ERROR_RESPONSES)

LISTING_MODELS = {
    "hackathon": Hackathon,
    "institution": Institution,
    "investor": Investor,
}


@v1_router.post(
    "/",
    response_model=IssueReportCreatedResponse,
    status_code=201,
)
def create_issue_report(
    report: IssueReportCreate,
    db: Session = Depends(get_db),
):
    listing_model = LISTING_MODELS[report.listing_type]

    listing = (
        db.query(listing_model)
        .filter(listing_model.id == report.listing_id)
        .first()
    )

    if listing is None:
        raise HTTPException(
            status_code=404,
            detail="Listing not found",
        )

    issue = IssueReport(
        listing_type=report.listing_type,
        listing_id=report.listing_id,
        issue_type=report.issue_type,
        description=report.description,
        proposed_changes=report.proposed_changes,
        status="pending",
    )

    db.add(issue)
    db.flush()

    scheduled = False

    if report.listing_type == "hackathon":
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        sources = (
            db.query(DiscoverySource)
            .join(
                DiscoveryEvent,
                DiscoveryEvent.source_id == DiscoverySource.source_id,
            )
            .filter(
                DiscoveryEvent.hackathon_id == report.listing_id,
                DiscoverySource.enabled.is_(True),
            )
            .distinct()
            .all()
        )

        for source in sources:
            if source.next_run_at > now:
                source.next_run_at = now

            db.add(
                IssueReportSource(
                    issue_report_id=issue.id,
                    source_id=source.source_id,
                    status="pending",
                )
            )

            scheduled = True

    if scheduled:
        issue.status = "queued"

    db.commit()
    db.refresh(issue)

    message = (
        "Issue report submitted and discovery re-evaluation scheduled"
        if scheduled
        else "Issue report submitted successfully; awaiting re-evaluation scheduling"
    )

    return {
        "message": message,
        "data": issue,
    }


@v1_router.get(
    "/",
    response_model=DataResponse[list[IssueReportResponse]],
    dependencies=[Depends(require_admin)],
)
def get_issue_reports(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(IssueReport)

    if status:
        query = query.filter(IssueReport.status == status)

    reports = (
        query.order_by(IssueReport.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "message": "Issue reports fetched successfully",
        "data": reports,
    }