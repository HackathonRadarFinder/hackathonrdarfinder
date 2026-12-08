<<<<<<< HEAD
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
=======
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Index, func
>>>>>>> origin/develop
from sqlalchemy.orm import relationship
from app.core.database import Base


class Hackathon(Base):
    __tablename__ = "hackathons"

    id = Column(Integer, primary_key=True, index=True)

    title = Column(String(255), nullable=False, index=True)

    organization_id = Column(
        Integer,
        ForeignKey("organizations.id"),
<<<<<<< HEAD
        nullable=True
    )

    start_date = Column(DateTime, nullable=True)
    end_date = Column(DateTime, nullable=True)
    registration_deadline = Column(DateTime, nullable=True)
=======
        nullable=True,
        index=True,
    )

    start_date = Column(DateTime, nullable=True, index=True)
    end_date = Column(DateTime, nullable=True)
    registration_deadline = Column(DateTime, nullable=True, index=True)
>>>>>>> origin/develop

    location = Column(String(255), nullable=True)
    mode = Column(String(50), nullable=True)

    prize = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)

    url = Column(String(500), nullable=True)
    source = Column(String(100), nullable=True)
    scraped_at = Column(DateTime, nullable=True)

    state = Column(String(100), index=True)
    institution_id = Column(Integer, ForeignKey("institutions.id"), index=True)
    registration_url = Column(String(500))
    eligibility = Column(Text)

    organization = relationship("Organization")
<<<<<<< HEAD
=======


# Keep PostgreSQL search and directory indexes represented in ORM metadata so
# Alembic's migration/model drift check sees the same schema as the migrations.
Index(
    "ix_hackathons_title_trgm",
    Hackathon.title,
    postgresql_using="gin",
    postgresql_ops={"title": "gin_trgm_ops"},
)
Index(
    "ix_hackathons_description_trgm",
    Hackathon.description,
    postgresql_using="gin",
    postgresql_ops={"description": "gin_trgm_ops"},
)
Index(
    "ix_hackathons_location_trgm",
    Hackathon.location,
    postgresql_using="gin",
    postgresql_ops={"location": "gin_trgm_ops"},
)
Index(
    "ix_hackathons_mode_trgm",
    Hackathon.mode,
    postgresql_using="gin",
    postgresql_ops={"mode": "gin_trgm_ops"},
)
Index(
    "ix_hackathons_state_start_date",
    func.lower(Hackathon.state),
    Hackathon.start_date,
)
Index(
    "ix_hackathons_institution_start_date",
    Hackathon.institution_id,
    Hackathon.start_date,
)
>>>>>>> origin/develop
