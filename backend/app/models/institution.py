"""Directory facts and unpublished announcements, separate from public events."""
import uuid
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, Uuid, func
from app.core.database import Base


class Institution(Base):
    __tablename__ = 'institutions'
    __table_args__ = (Index('ix_institutions_district', 'district'),)
    id = Column(Integer, primary_key=True)
    identifier = Column(String(120), unique=True, nullable=False)
    external_id = Column(String(120), index=True)
    name = Column(String(255), nullable=False)
    state = Column(String(100), nullable=False, index=True)
    district = Column(String(150))
    city = Column(String(150))
    category = Column(String(100), nullable=False)
    university = Column(String(255))
    country = Column(String(100), nullable=False, default='India')
    website = Column(String(500))
    website_verified_at = Column(DateTime)
    event_urls = Column(JSON, nullable=False, default=list)
    provenance = Column(JSON, nullable=False)
    last_verified_at = Column(DateTime, nullable=False)
    permission_status = Column(String(30), nullable=False, default='awaiting_permission')


class Announcement(Base):
    __tablename__ = 'discovery_announcements'
    __table_args__ = (UniqueConstraint('source_id', 'fingerprint', name='uq_announcement_revision'),)
    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id = Column(Uuid(as_uuid=True), ForeignKey('sources.id'), nullable=False)
    institution_id = Column(Integer, ForeignKey('institutions.id'), nullable=True)
    fingerprint = Column(String(64), nullable=False)
    payload = Column(JSON, nullable=False)
    evidence = Column(JSON, nullable=False)
    status = Column(String(20), nullable=False, default='pending', index=True)
    observed_at = Column(DateTime, nullable=False)
    last_seen_at = Column(DateTime, nullable=False)
    reviewed_at = Column(DateTime)
    reviewer_id = Column(Uuid(as_uuid=True), ForeignKey('users.id'))
    review_note = Column(Text)
    hackathon_id = Column(Integer, ForeignKey('hackathons.id'))


# Keep PostgreSQL-only directory and search indexes visible to Alembic metadata.
Index(
    "ix_institutions_country_state_district_category",
    func.lower(Institution.country),
    func.lower(Institution.state),
    func.lower(Institution.district),
    func.lower(Institution.category),
)
Index(
    "ix_institutions_state_district",
    func.lower(Institution.state),
    func.lower(Institution.district),
)
Index(
    "ix_institutions_name_id",
    Institution.name,
    Institution.id,
)
Index(
    "ix_institutions_lower_university",
    func.lower(Institution.university),
)
Index(
    "ix_institutions_name_trgm",
    Institution.name,
    postgresql_using="gin",
    postgresql_ops={"name": "gin_trgm_ops"},
)
Index(
    "ix_institutions_university_trgm",
    Institution.university,
    postgresql_using="gin",
    postgresql_ops={"university": "gin_trgm_ops"},
)
Index(
    "ix_institutions_city_trgm",
    Institution.city,
    postgresql_using="gin",
    postgresql_ops={"city": "gin_trgm_ops"},
)
Index(
    "ix_institutions_state_trgm",
    Institution.state,
    postgresql_using="gin",
    postgresql_ops={"state": "gin_trgm_ops"},
)
Index(
    "ix_institutions_district_trgm",
    Institution.district,
    postgresql_using="gin",
    postgresql_ops={"district": "gin_trgm_ops"},
)
