"""Schemas for public listing issue reports."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.responses import DataResponse


class IssueReportCreate(BaseModel):
    listing_type: Literal["hackathon", "institution", "investor"]
    listing_id: int = Field(gt=0)

    issue_type: Literal[
        "incorrect_information",
        "outdated_information",
        "broken_link",
        "duplicate_listing",
        "missing_information",
        "other",
    ]

    description: str | None = Field(default=None, max_length=3000)
    proposed_changes: dict[str, Any] | None = None


class IssueReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_type: str
    listing_id: int
    issue_type: str
    description: str | None = None
    proposed_changes: dict[str, Any] | None = None
    status: str
    processing_attempts: int
    processing_result: str | None = None
    processed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class IssueReportCreatedResponse(DataResponse[IssueReportResponse]):
    pass