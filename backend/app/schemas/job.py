"""Request/response contracts for /jobs, /internships and the admin ingestion write path."""
from datetime import date, datetime, timezone
import re
from typing import Annotated, Literal

from pydantic import (
    BaseModel, ConfigDict, Field, HttpUrl, PlainSerializer, StringConstraints,
    computed_field, field_validator, model_validator,
)

from app.schemas.responses import MessageResponse

JobType = Literal["job", "internship", "apprenticeship", "entry_level"]
Seniority = Literal["intern", "entry", "junior", "mid", "senior", "lead", "executive"]
RemoteMode = Literal["remote", "hybrid", "onsite"]
SortOrder = Literal["posted_desc", "posted_asc", "expiring_soon", "title"]
ArchiveReason = Literal["closed", "expired"]


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# Stored values are naive UTC; the API always states the zone explicitly.
UtcDatetime = Annotated[datetime, PlainSerializer(_utc_iso, return_type=str)]


def normalize_skill(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _clean_skills(value):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    cleaned: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError("Skills must be strings")
        for part in item.split(","):
            skill = normalize_skill(part)
            if skill:
                if len(skill) > 50:
                    raise ValueError("Each skill must be at most 50 characters")
                if skill not in cleaned:
                    cleaned.append(skill)
    return cleaned


class JobCreate(BaseModel):
    """Ingestion payload. Unknown values stay null; nothing is guessed (NFR-05)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    employer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    employer_website: HttpUrl | None = Field(default=None, max_length=500)
    job_type: JobType
    seniority: Seniority | None = None
    location: str | None = Field(default=None, min_length=1, max_length=255)
    country: str | None = Field(default=None, min_length=1, max_length=100)
    remote_mode: RemoteMode | None = None
    compensation: str | None = Field(default=None, min_length=1, max_length=255)
    skills: list[str] = Field(default_factory=list, max_length=30)
    eligibility: str | None = Field(default=None, min_length=1, max_length=5000)
    description: str | None = Field(default=None, min_length=1, max_length=20000)
    experience_min_years: int | None = Field(default=None, ge=0, le=60)
    experience_max_years: int | None = Field(default=None, ge=0, le=60)
    fresher_exception: bool = False
    application_url: HttpUrl = Field(max_length=500)
    canonical_url: HttpUrl | None = Field(default=None, max_length=500)
    requisition_id: str | None = Field(default=None, min_length=1, max_length=120)
    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    source_url: HttpUrl | None = Field(default=None, max_length=500)
    posted_at: datetime | None = None
    closing_date: datetime | None = None

    @field_validator("skills", mode="before")
    @classmethod
    def clean_skills(cls, value):
        return _clean_skills(value)

    @field_validator("posted_at", "closing_date")
    @classmethod
    def to_naive_utc(cls, value: datetime | None):
        # Naive inputs are interpreted as UTC; offset-bearing inputs are converted to UTC.
        if value is not None and value.tzinfo is not None:
            try:
                return value.astimezone(timezone.utc).replace(tzinfo=None)
            except OverflowError:
                raise ValueError("Datetime is outside supported UTC range") from None
        return value

    @model_validator(mode="after")
    def validate_consistency(self):
        low, high = self.experience_min_years, self.experience_max_years
        if low is not None and high is not None and high < low:
            raise ValueError("experience_max_years must not be less than experience_min_years")
        if self.job_type == "internship" and self.seniority not in (None, "intern", "entry"):
            raise ValueError("An internship cannot have a senior seniority level")
        if self.posted_at and self.closing_date and self.closing_date < self.posted_at:
            raise ValueError("closing_date must not precede posted_at")
        return self


class EmployerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    website: str | None = None


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    employer: EmployerOut
    job_type: JobType
    seniority: str | None = None
    location: str | None = None
    country: str | None = None
    remote_mode: str | None = None
    compensation: str | None = None
    skills: list[str] = Field(default_factory=list)
    eligibility: str | None = None
    description: str | None = None
    experience_min_years: int | None = None
    experience_max_years: int | None = None
    fresher_eligible: bool
    fresher_exception: bool
    application_url: str
    canonical_url: str | None = None
    requisition_id: str | None = None
    source: str
    source_url: str | None = None
    posted_at: UtcDatetime | None = None
    first_published_at: UtcDatetime
    closing_date: UtcDatetime | None = None
    visible_until: UtcDatetime
    status: str
    closed_at: UtcDatetime | None = None
    last_checked_at: UtcDatetime
    archive_reason: ArchiveReason | None = None

    @computed_field
    @property
    def unknown_fields(self) -> list[str]:
        """Fields the source did not publish, so clients can show 'unknown' (never a guess)."""
        unknown = [
            name for name in ("location", "country", "remote_mode", "compensation", "eligibility",
                              "posted_at", "closing_date", "seniority")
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
    """Shared discovery filters (JOB-03). All supplied filters are combined with AND."""

    model_config = ConfigDict(extra="forbid")

    role: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = Field(
        default=None, description="Case-insensitive substring of the job title.")
    skills: list[str] = Field(
        default_factory=list, max_length=10,
        description="Repeat the parameter or comma-separate values, e.g. skills=python,sql.")
    skills_match: Literal["any", "all"] = "any"
    remote_mode: RemoteMode | None = None
    location: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None = Field(
        default=None, description="Case-insensitive substring of the location or country.")
    country: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = None
    employer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None = Field(
        default=None, description="Case-insensitive substring of the employer name.")
    employer_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    posted_within_days: int | None = Field(default=None, ge=1, le=365)
    posted_after: date | None = Field(default=None, description="Inclusive posted date (YYYY-MM-DD, UTC).")
    fresher_only: bool = Field(
        default=True,
        description="Exclude senior-only roles unless marked as exceptions. Set false to include them.")
    sort: SortOrder = "posted_desc"
    page: int = Field(default=1, ge=1, le=2_147_483_647)
    page_size: int = Field(default=20, ge=1, le=100)

    @field_validator("skills", mode="before")
    @classmethod
    def clean_skills(cls, value):
        return _clean_skills(value)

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
    """/jobs also covers apprenticeships and generic entry-level roles."""

    job_type: Literal["job", "apprenticeship", "entry_level"] | None = None


class JobsArchiveParams(JobsListParams):
    reason: ArchiveReason | None = None


class InternshipsArchiveParams(JobListParams):
    reason: ArchiveReason | None = None
