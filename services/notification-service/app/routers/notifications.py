from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Notification
from app.security import require_role

router = APIRouter(prefix="/v1/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: str
    order_id: int
    user_id: int
    username: str
    message: str
    correlation_id: str
    created_at: str


@router.get(
    "",
    response_model=list[NotificationOut],
    dependencies=[Depends(require_role("admin"))],
)
def list_notifications(
    db: Annotated[Session, Depends(get_db)], order_id: int | None = None
):
    """Bukti event order.created sudah diterima (untuk demo)."""
    query = select(Notification).order_by(Notification.id)
    if order_id is not None:
        query = query.where(Notification.order_id == order_id)
    return db.scalars(query).all()
