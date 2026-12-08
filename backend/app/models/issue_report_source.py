"""Track discovery source processing for issue reports."""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)

from app.core.database import Base


class IssueReportSource(Base):
    __tablename__ = "issue_report_sources"

    __table_args__ = (
        UniqueConstraint(
            "issue_report_id",
            "source_id",
            name="uq_issue_report_source",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    issue_report_id = Column(
        Integer,
        ForeignKey("issue_reports.id"),
        nullable=False,
    )

    source_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("discovery_sources.source_id"),
        nullable=False,
    )

    discovery_run_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("discovery_runs.id"),
        nullable=True,
    )

    status = Column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    processing_result = Column(Text, nullable=True)

    processed_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )