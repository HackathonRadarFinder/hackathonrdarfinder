from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.database import get_db
from app.schemas.event import EventCreate, EventListParams, EventListResponse, EventResponse
from app.schemas.responses import DatabaseId, DataResponse, ERROR_RESPONSES, MessageResponse
from app.services import event_service

<<<<<<< HEAD
router = APIRouter(prefix="/events", tags=["Events"], responses=ERROR_RESPONSES)


@router.get("/", response_model=EventListResponse | DataResponse[list[EventResponse]])
=======
v1_router = APIRouter(responses=ERROR_RESPONSES)
router = APIRouter(prefix="/events", tags=["Events"], responses=ERROR_RESPONSES)


@v1_router.get("/", response_model=EventListResponse | DataResponse[list[EventResponse]])
>>>>>>> origin/develop
def get_events(
    query: Annotated[EventListParams, Query()],
    db: Session = Depends(get_db),
):
    """List all events for legacy callers, or opt in with any supported query parameter.

    Paginated responses retain message/data and add total, page and page_size.
    The defaults are page 1 and size 10 (maximum 100). Location and mode match
    literal, case-insensitive substrings; all supplied filters are combined.
    start_from and start_to are inclusive UTC calendar dates (YYYY-MM-DD).
    Events with an unknown start date are excluded only when a date filter is supplied.
    A page beyond the matching results returns an empty data list.
<<<<<<< HEAD
=======

    v4.1 filters (BAC-02): category (college, corporate, community, government,
    startup, other), tags (repeat the parameter; an event must have every tag),
    lifecycle_state (upcoming, active, completed, cancelled), country, region
    (state) and city (case-insensitive exact match).
    Each event includes organizer_contact with name, designation, email and phone.
    Every field has a value plus its provenance (source_url, verified_at); missing
    values are returned as "unknown" and are never guessed.
>>>>>>> origin/develop
    """
    if any(value is not None for value in query.model_dump().values()):
        return {"message": "Events fetched successfully", **event_service.get_event_page(db, query)}
    return {"message": "Events fetched successfully", "data": event_service.get_events(db)}


<<<<<<< HEAD
@router.get("/{event_id}", response_model=DataResponse[EventResponse])
=======
@v1_router.get("/{event_id}", response_model=DataResponse[EventResponse])
>>>>>>> origin/develop
def get_event(event_id: DatabaseId, db: Session = Depends(get_db)):
    return {"message": "Event fetched successfully", "data": event_service.get_event(db, event_id)}


<<<<<<< HEAD
@router.post("/", response_model=DataResponse[EventResponse], dependencies=[Depends(require_admin)])
=======
@v1_router.post("/", response_model=DataResponse[EventResponse], dependencies=[Depends(require_admin)])
>>>>>>> origin/develop
def create_event(event: EventCreate, db: Session = Depends(get_db)):
    return {"message": "Event created successfully", "data": event_service.create_event(db, event)}


<<<<<<< HEAD
@router.put("/{event_id}", response_model=DataResponse[EventResponse], dependencies=[Depends(require_admin)])
=======
@v1_router.put("/{event_id}", response_model=DataResponse[EventResponse], dependencies=[Depends(require_admin)])
>>>>>>> origin/develop
def update_event(event_id: DatabaseId, event: EventCreate, db: Session = Depends(get_db)):
    return {"message": "Event updated successfully", "data": event_service.update_event(db, event_id, event)}


<<<<<<< HEAD
@router.delete("/{event_id}", response_model=MessageResponse, dependencies=[Depends(require_admin)])
def delete_event(event_id: DatabaseId, db: Session = Depends(get_db)):
    event_service.delete_event(db, event_id)
    return {"message": "Event deleted successfully"}
=======
@v1_router.delete("/{event_id}", response_model=MessageResponse, dependencies=[Depends(require_admin)])
def delete_event(event_id: DatabaseId, db: Session = Depends(get_db)):
    event_service.delete_event(db, event_id)
    return {"message": "Event deleted successfully"}


router.include_router(v1_router)
>>>>>>> origin/develop
