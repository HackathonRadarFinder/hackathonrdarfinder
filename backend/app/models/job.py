"""Employers and fresher-focused job/internship listings (SRS JOB-01..JOB-03).

Datetimes are stored as timezone-naive UTC, matching the existing event tables.
"""
from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class Employer(Base):
    __tablename__ = "employers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    # Case/punctuation-insensitive identity used to avoid duplicate employers.
    normalized_name = Column(String(255), nullable=False, unique=True)
    website = Column(String(500))
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    jobs = relationship("Job", back_populates="employer")


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("employer_id", "requisition_id", name="uq_jobs_employer_requisition"),
        Index("ix_jobs_listing", "status", "job_type", "visible_until"),
    )

    id = Column(Integer, primary_key=True, index=True)
    employer_id = Column(Integer, ForeignKey("employers.id"), nullable=False, index=True)

    title = Column(String(255), nullable=False, index=True)
    # job | internship | apprenticeship | entry_level
    job_type = Column(String(20), nullable=False)
    # intern | entry | junior | mid | senior | lead | executive; NULL means unknown.
    seniority = Column(String(20))

    location = Column(String(255))
    country = Column(String(100), index=True)
    # remote | hybrid | onsite; NULL means unknown.
    remote_mode = Column(String(20), index=True)

    compensation = Column(String(255))  # only when published by the source
    eligibility = Column(Text)
    description = Column(Text)
    experience_min_years = Column(Integer)
    experience_max_years = Column(Integer)

    # Evaluated on write; senior-only roles are False unless fresher_exception is set.
    fresher_exception = Column(Boolean, nullable=False, default=False)
    fresher_eligible = Column(Boolean, nullable=False, default=True, index=True)

    application_url = Column(String(500), nullable=False)  # external application link
    canonical_url = Column(String(500), unique=True)
    requisition_id = Column(String(120))
    source = Column(String(100), nullable=False)
    source_url = Column(String(500))

    posted_at = Column(DateTime)  # date the source says it was posted, when known
    first_published_at = Column(DateTime, nullable=False)  # starts the 14-day window; never reset
    closing_date = Column(DateTime)
    # min(first_published_at + 14 days, closing_date); listing is active only before this instant.
    visible_until = Column(DateTime, nullable=False)

    status = Column(String(20), nullable=False, default="open")  # open | closed
    closed_at = Column(DateTime)
    last_checked_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now())

    employer = relationship("Employer", back_populates="jobs")
    skill_rows = relationship(
        "JobSkill", cascade="all, delete-orphan", order_by="JobSkill.skill", lazy="selectin"
    )

    @property
    def skills(self) -> list[str]:
        return [row.skill for row in self.skill_rows]


class JobSkill(Base):
    """One normalized (lower-case) skill per row so skill filters stay indexed and portable."""

    __tablename__ = "job_skills"

    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    skill = Column(String(50), primary_key=True, index=True)
