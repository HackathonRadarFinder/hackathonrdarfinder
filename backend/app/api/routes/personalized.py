"""Private account preference storage and transparent catalog matching."""
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy.orm import Session
from app.api.deps import get_current_db_user
from app.core.database import get_db
from app.schemas.event import EventResponse
from app.services import personalized

v1_router = APIRouter()
router = APIRouter(prefix='/account', tags=['Personalization'])


class DiscoveryPreferences(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    preferred_location: str = Field(default='', max_length=100)
    preferred_mode: str = Field(default='', max_length=50)
    interests: str = Field(default='', max_length=255)
    in_app_reminders: StrictBool = True
    skills: str = Field(default='', max_length=255)
    preferred_roles: str = Field(default='', max_length=255)
    remote_preference: Literal['', 'remote', 'hybrid', 'onsite'] = ''
    preferred_job_type: Literal['', 'job', 'internship'] = ''

    @field_validator('preferred_location', 'preferred_mode', 'interests', 'skills', 'preferred_roles')
    @classmethod
    def text_without_controls(cls, value):
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError('Preference text cannot contain control characters')
        return value


class Recommendation(BaseModel):
    event: EventResponse
    reasons: list[str]
    relevance_score: int


class JobSummary(BaseModel):
    # Field names match the frontend's /jobs and /internships items. Missing values are the string "unknown", never guessed.
    id: int | str
    kind: str
    title: str
    role: str
    employer: str
    location: str
    remote_mode: str
    employment_type: str
    skills: list[str] | str
    posted_at: str
    updated_at: str
    apply_url: str
    source: str


class JobRecommendation(BaseModel):
    job: JobSummary
    reasons: list[str]
    relevance_score: int


class Recommendations(BaseModel):
    data: list[Recommendation]
    method: str
    scanned: int
    truncated: bool
    message: str
    jobs: list[JobRecommendation] = []
    jobs_scanned: int = 0
    jobs_message: str = ''


@v1_router.get('/discovery-preferences', response_model=DiscoveryPreferences)
def preferences(user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    return personalized.get_preferences(db, user.id)


@v1_router.put('/discovery-preferences', response_model=DiscoveryPreferences)
def save_preferences(body: DiscoveryPreferences, user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    return personalized.update_preferences(db, user.id, body)


@v1_router.get('/recommendations', response_model=Recommendations)
def recommendations(limit: Annotated[int, Query(ge=1, le=50)] = 12,
                    user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    return personalized.recommendations(db, user.id, limit)


router.include_router(v1_router)
