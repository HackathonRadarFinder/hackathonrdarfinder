"""Response and query contracts for the /api/v1/jobs and /api/v1/internships read APIs (JOB-01..JOB-03)."""
from datetime import date, datetime, timezone
import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints, computed_field,
    field_validator, model_validator,
)

from app.schemas.responses import MessageResponse

RemoteMode = Literal["remote", "hybrid", "onsite"]
SortOrder = Literal["posted_desc", "posted_asc", "title"]
ArchiveReason = Literal["archived", "closed", "expired"]
SKILL_PATTERN = re.compile(r"^[a-z0-9][a-z0-9 .+#/&_-]{0,49}$")
FilterText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# Stored values are naive UTC; the API always states the zone so browsers do not read them as local time.
UtcDatetime = Annotated[datetime, PlainSerializer(_utc_iso, return_type=str)]


class JobResponse(BaseModel):
    id: UUID
    title: str
    employer: str
    employer_id: UUID
    job_type: str
    seniority: str | None = None
    location: str | None = None
    city: str | None = None
    country: str | None = None
    remote_mode: str | None = None
    compensation: str | None = None
    skills: list[str] = Field(default_factory=list)
    eligibility: str | None = None
    experience_min_years: int | None = None
    experience_max_years: int | None = None
    apply_url: str
    canonical_url: str | None = None
    source: str
    source_url: str | None = None
    external_id: str | None = None
    posted_at: UtcDatetime | None = None
    first_published_at: UtcDatetime
    closes_at: UtcDatetime | None = None
    visible_until: UtcDatetime
    last_checked_at: UtcDatetime
    updated_at: UtcDatetime  # alias of last_checked_at, the name the portal reads
    archive_reason: ArchiveReason | None = None

    @computed_field
    @property
    def unknown_fields(self) -> list[str]:
        """Values the source did not publish; clients show 'unknown' instead of a guess."""
        unknown = [
            name for name in ("location", "country", "remote_mode", "compensation", "eligibility",
                              "posted_at", "closes_at", "seniority")
            if getattr(self, name) is None
        ]
        if self.experience_min_years is None and self.experience_max_years is None:
            unknown.append("experience")
        if not self.skills:
            unknown.append("skills")
        return unknown


class JobListResponse(MessageResponse):
    data: list[JobResponse]
    total: int
    page: int
    page_size: int


class JobListParams(BaseModel):
    """Discovery filters shared by every list endpoint. Supplied filters combine with AND."""

    model_config = ConfigDict(extra="forbid")

    role: FilterText | None = Field(default=None, description="Case-insensitive part of the job title.")
    skills: list[str] = Field(
        default_factory=list, max_length=10,
        description="Repeat the parameter or comma-separate, e.g. skills=python,sql.")
    skills_match: Literal["any", "all"] = "any"
    remote_mode: RemoteMode | None = None
    experience: str | None = None
    location: FilterText | None = Field(default=None, description="Part of the location text, city or country.")
    country: FilterText | None = None
    employer: FilterText | None = Field(default=None, description="Case-insensitive part of the employer name.")
    employer_id: UUID | None = None
    posted_within_days: int | None = Field(default=None, ge=1, le=365)
    posted_after: date | None = Field(default=None, description="Inclusive posted date, YYYY-MM-DD (UTC).")
    fresher_only: bool = Field(
        default=True, description="Hide senior-only roles. Set false to include them.")
    sort: SortOrder = "posted_desc"
    page: int = Field(default=1, ge=1, le=2_147_483_647)
    page_size: int = Field(default=20, ge=1, le=100)

    @field_validator("skills", mode="before")
    @classmethod
    def clean_skills(cls, value):
        if value is None:
            return []
        items = [value] if isinstance(value, str) else value
        cleaned: list[str] = []
        for item in items:
            if not isinstance(item, str):
                raise ValueError("Skills must be strings")
            for part in item.split(","):
                skill = re.sub(r"\s+", " ", part.strip().lower())
                if not skill:
                    continue
                if not SKILL_PATTERN.match(skill):
                    raise ValueError("Skills may use letters, digits, spaces and . + # / & _ - (max 50 characters)")
                if skill not in cleaned:
                    cleaned.append(skill)
        return cleaned

    @field_validator("posted_after", mode="before")
    @classmethod
    def require_calendar_date(cls, value):
        if value is None or type(value) is date:
            return value
        if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
            raise ValueError("Use an ISO calendar date in YYYY-MM-DD format")
        return value

    @model_validator(mode="after")
    def validate_exclusive(self):
        if self.posted_within_days is not None and self.posted_after is not None:
            raise ValueError("Use either posted_within_days or posted_after, not both")
        return self


class JobsListParams(JobListParams):
    """/jobs also covers apprenticeships."""

    job_type: Literal["job", "apprenticeship"] | None = None


class JobsArchiveParams(JobsListParams):
    reason: ArchiveReason | None = None


class InternshipsArchiveParams(JobListParams):
    reason: ArchiveReason | None = None
