from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    # UNIQUE = kunci idempotensi: event dengan event_id yang sama tidak pernah tersimpan dua kali.
    event_id: Mapped[str] = mapped_column(String(36), unique=True)
    order_id: Mapped[int] = mapped_column(index=True)
    user_id: Mapped[int]
    username: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    correlation_id: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[str] = mapped_column(String(32))  # ISO 8601 UTC, saat dicatat
