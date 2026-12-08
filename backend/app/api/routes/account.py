<<<<<<< HEAD
"""Account-owned saved events and explicit email consent; no SMTP in requests."""
from fastapi import APIRouter, Depends
=======
"""Account-owned saved items and explicit alert consent; no SMTP in requests."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path
>>>>>>> origin/develop
from pydantic import BaseModel, ConfigDict, StrictBool, Field, field_validator
from sqlalchemy import select, delete
from sqlalchemy.orm import Session

from app.api.deps import get_current_db_user, get_current_user
from app.core.database import get_db
from app.models.core import Preference, SavedItem, Notification, AuditLog
from app.models.hackathon import Hackathon
from app.schemas.event import EventResponse
from app.schemas.user import UserResponse
from app.schemas.responses import DatabaseId, DataResponse, MessageResponse
from app.services.database import database_operation
from app.services.event_service import get_event, with_attribution

<<<<<<< HEAD
router = APIRouter(prefix="/account", tags=["Account"])

=======
v1_router = APIRouter()
router = APIRouter(prefix="/account", tags=["Account"])

SavedEntityType = Literal["jobs", "internships", "investors"]
SavedEntityId = Annotated[str, Path(min_length=1, max_length=77)]

>>>>>>> origin/develop

class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)

    @field_validator('name')
    @classmethod
    def name_without_controls(cls, value):
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise ValueError('Display name cannot contain control characters')
        return value


<<<<<<< HEAD
@router.put('/profile', response_model=UserResponse)
=======
@v1_router.put('/profile', response_model=UserResponse)
>>>>>>> origin/develop
def update_profile(body: ProfileUpdate, user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    """Update the authenticated account's display name; identity and roles are immutable here."""
    with database_operation(db):
        profile = get_current_user(user)  # Validate the current role before any write.
        if user.name != body.name:
            user.name = body.name
            db.add(AuditLog(user_id=user.id, action='account_profile_updated', entity_type='user',
                entity_id=user.id, details='{"changed_fields":["name"]}'))
            db.commit()
        return {**profile, "name": user.name}


class ReminderPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_reminders: StrictBool = False
    email_registration_reminders: StrictBool = True
    email_upcoming_reminders: StrictBool = True


<<<<<<< HEAD
@router.get("/saved", response_model=DataResponse[list[EventResponse]])
=======
class SavedSearchAlertPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_saved_search_alerts: StrictBool = False
    in_app_saved_search_alerts: StrictBool = False
    saved_search_alert_frequency: Literal["daily", "weekly"] = "daily"


def _saved_entity_key(entity_type: SavedEntityType, entity_id: str) -> str:
    """Preference keys provide durable, per-user bookmarks for catalog types
    that do not yet have backend entity tables.

    Hackathon bookmarks continue to use SavedItem and its foreign key.
    """
    if entity_id != entity_id.strip() or any(ord(char) < 32 or ord(char) == 127 for char in entity_id):
        raise HTTPException(status_code=422, detail="Invalid saved item identifier")
    return f"saved_item:{entity_type}:{entity_id}"


@v1_router.get("/saved", response_model=DataResponse[list[EventResponse]])
>>>>>>> origin/develop
def saved_events(user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    with database_operation(db):
        rows = db.scalars(select(Hackathon).join(SavedItem).where(
            SavedItem.user_id == user.id).order_by(Hackathon.id)).all()
        return {"message": "Saved events fetched", "data": with_attribution(db, rows)}


<<<<<<< HEAD
@router.put("/saved/{event_id}", response_model=MessageResponse)
=======
@v1_router.put("/saved/{event_id}", response_model=MessageResponse)
>>>>>>> origin/develop
def save_event(event_id: DatabaseId, user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    event = get_event(db, event_id)
    with database_operation(db, "Event is already saved; refresh saved events"):
        if db.scalar(select(SavedItem.id).where(
                SavedItem.user_id == user.id, SavedItem.hackathon_id == event_id)) is None:
            db.add(SavedItem(user_id=user.id, hackathon_id=event_id))
            db.add(Notification(user_id=user.id, title="Event saved",
                                message=f"Saved {event.title}. Email reminders require your consent and an enabled worker."))
            db.commit()
        return {"message": "Event saved"}


<<<<<<< HEAD
@router.delete("/saved/{event_id}", response_model=MessageResponse)
=======
@v1_router.delete("/saved/{event_id}", response_model=MessageResponse)
>>>>>>> origin/develop
def unsave_event(event_id: DatabaseId, user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    with database_operation(db):
        db.execute(delete(SavedItem).where(SavedItem.user_id == user.id, SavedItem.hackathon_id == event_id))
        db.commit()
        return {"message": "Event removed from saved events"}


<<<<<<< HEAD
@router.get("/preferences", response_model=ReminderPreferences)
=======
@v1_router.get("/saved/{entity_type}/items", response_model=DataResponse[list[str]])
def saved_entity_items(entity_type: SavedEntityType, user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    """List this account's saved jobs, internships, or investors."""
    prefix = f"saved_item:{entity_type}:"
    with database_operation(db):
        rows = db.scalars(select(Preference.key).where(
            Preference.user_id == user.id, Preference.key.startswith(prefix), Preference.value == "true"
        ).order_by(Preference.key)).all()
        return {"message": f"Saved {entity_type} fetched", "data": [key[len(prefix):] for key in rows]}


@v1_router.put("/saved/{entity_type}/items/{entity_id}", response_model=MessageResponse)
def save_entity_item(entity_type: SavedEntityType, entity_id: SavedEntityId,
                     user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    """Save a job, internship, or investor identifier for the authenticated account."""
    key = _saved_entity_key(entity_type, entity_id)
    with database_operation(db, "Saved item changed concurrently; retry the request"):
        row = db.scalar(select(Preference).where(Preference.user_id == user.id, Preference.key == key))
        if row is None:
            db.add(Preference(user_id=user.id, key=key, value="true"))
            db.commit()
        return {"message": f"{entity_type[:-1].capitalize()} saved"}


@v1_router.delete("/saved/{entity_type}/items/{entity_id}", response_model=MessageResponse)
def unsave_entity_item(entity_type: SavedEntityType, entity_id: SavedEntityId,
                       user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    """Remove a saved job, internship, or investor identifier from this account."""
    key = _saved_entity_key(entity_type, entity_id)
    with database_operation(db):
        db.execute(delete(Preference).where(Preference.user_id == user.id, Preference.key == key))
        db.commit()
        return {"message": f"{entity_type[:-1].capitalize()} removed from saved items"}


@v1_router.get("/preferences", response_model=ReminderPreferences)
>>>>>>> origin/develop
def preferences(user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    with database_operation(db):
        values = dict(db.execute(select(Preference.key, Preference.value).where(
            Preference.user_id == user.id, Preference.key.in_(ReminderPreferences.model_fields))).all())
        return {key: values.get(key, "true" if field.default else "false") == "true"
                for key, field in ReminderPreferences.model_fields.items()}


<<<<<<< HEAD
@router.put("/preferences", response_model=ReminderPreferences)
=======
@v1_router.put("/preferences", response_model=ReminderPreferences)
>>>>>>> origin/develop
def update_preferences(body: ReminderPreferences, user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    with database_operation(db, "Preferences changed concurrently; reload and retry"):
        for key, value in body.model_dump().items():
            row = db.scalar(select(Preference).where(Preference.user_id == user.id, Preference.key == key))
            if row is None:
                row = Preference(user_id=user.id, key=key)
                db.add(row)
            row.value = "true" if value else "false"
        db.commit()
        return body
<<<<<<< HEAD
=======


@v1_router.get("/saved-search-alert-preferences", response_model=SavedSearchAlertPreferences)
def saved_search_alert_preferences(user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    """Return saved-search channel consent and the configured alert cadence."""
    with database_operation(db):
        values = dict(db.execute(select(Preference.key, Preference.value).where(
            Preference.user_id == user.id,
            Preference.key.in_(SavedSearchAlertPreferences.model_fields),
        )).all())
        result = {}
        for key, field in SavedSearchAlertPreferences.model_fields.items():
            default = field.default
            if isinstance(default, bool):
                result[key] = values.get(key, "true" if default else "false") == "true"
            else:
                result[key] = values.get(key, default)
        return result


@v1_router.put("/saved-search-alert-preferences", response_model=SavedSearchAlertPreferences)
def update_saved_search_alert_preferences(body: SavedSearchAlertPreferences,
                                          user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    """Persist explicit channel opt-ins and the daily/weekly alert frequency."""
    with database_operation(db, "Preferences changed concurrently; reload and retry"):
        for key, value in body.model_dump().items():
            row = db.scalar(select(Preference).where(Preference.user_id == user.id, Preference.key == key))
            if row is None:
                row = Preference(user_id=user.id, key=key)
                db.add(row)
            row.value = ("true" if value else "false") if isinstance(value, bool) else value
        db.commit()
        return body


router.include_router(v1_router)
>>>>>>> origin/develop
