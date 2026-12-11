"""Issue reports for public listing corrections and automated re-evaluation."""

from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    String,
    Text,
    JSON,
    func,
)

from app.core.database import Base


class IssueReport(Base):
    __tablename__ = "issue_reports"

    id = Column(Integer, primary_key=True, index=True)

    listing_type = Column(String(50), nullable=False)
    listing_id = Column(Integer, nullable=False)

    issue_type = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)

    proposed_changes = Column(JSON, nullable=True)

    status = Column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    processing_attempts = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    last_error = Column(Text, nullable=True)
    processing_result = Column(Text, nullable=True)

    processed_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )