"""Pesan di layar Reminders."""

from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Notification


def notify(
    db: Session, *, user_id: int, kind: str, about: str, title: str, body: str, now: datetime
) -> bool:
    """`about` membuat pesan yang sama tidak terkirim dua kali. False kalau sudah pernah."""
    row = db.execute(
        insert(Notification)
        .values(
            user_id=user_id,
            kind=kind,
            title=title,
            body=body,
            dedupe_key=f"{kind}:{about}",
            scheduled_for=now,
            sent_at=now,
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(Notification.id)
    )
    return row.first() is not None
