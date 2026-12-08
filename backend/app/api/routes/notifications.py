from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_db_user
from app.core.database import get_db
from app.models.core import Notification
from app.schemas.notification import NotificationResponse
from app.schemas.responses import DataResponse
from app.services.database import database_operation

<<<<<<< HEAD
=======
v1_router = APIRouter()
>>>>>>> origin/develop
router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"]
)


<<<<<<< HEAD
@router.get("/", response_model=DataResponse[list[NotificationResponse]])
=======
@v1_router.get("/", response_model=DataResponse[list[NotificationResponse]])
>>>>>>> origin/develop
def get_notifications(user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    with database_operation(db):
        rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                          .order_by(Notification.created_at.desc(), Notification.id).limit(100)).all()
        return {"message": "Latest account notifications", "data": rows}


<<<<<<< HEAD
@router.put("/{notification_id}/read", response_model=NotificationResponse)
=======
@v1_router.put("/{notification_id}/read", response_model=NotificationResponse)
>>>>>>> origin/develop
def mark_read(notification_id: UUID, user=Depends(get_current_db_user), db: Session = Depends(get_db)):
    with database_operation(db):
        row = db.scalar(select(Notification).where(Notification.id == notification_id,
                                                   Notification.user_id == user.id))
        if row is None:
            raise HTTPException(status_code=404, detail="Notification not found")
        row.is_read = True
        db.commit()
        db.refresh(row)
        return row
<<<<<<< HEAD
=======


router.include_router(v1_router)
>>>>>>> origin/develop
