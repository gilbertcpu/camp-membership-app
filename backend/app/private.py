"""Sesi private: jam yang ditawarkan, pindah jam, batal, dan coach yang berhalangan.

- 1 pembelian = 1 sesi 60 menit dengan satu coach.
- Jam mengikuti jam buka cabang (dijaga juga oleh trigger di database).
- Ganti jam bebas biaya dan tanpa batas, sampai 1 jam sebelum sesi. Tidak ada pengembalian uang.
- Coach berhalangan: member memilih jam baru dengan coach yang sama.
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clock import WIB, day_of, moment_text, start_of
from app.models import (
    BranchHours,
    Coach,
    CoachAvailability,
    CoachTimeOff,
    PrivateSession,
    PrivateSessionChange,
)
from app.notify import notify
from app.presenters import CHANGE_CLOSES
from app.schemas import SlotDayOut, SlotOut

LENGTH = timedelta(minutes=60)
# Paling cepat 1 jam dari sekarang, supaya coach sempat tahu.
NOTICE = timedelta(hours=1)
DAYS_SHOWN = 10


class SlotTakenError(Exception):
    pass


class TooLateError(Exception):
    pass


def open_days(
    db: Session,
    coach_id: int,
    branch_id: int,
    now: datetime,
    *,
    ignore: int | None = None,
    count: int = DAYS_SHOWN,
) -> list[SlotDayOut]:
    """Hari dan jam yang bisa dipilih. `ignore`: sesi yang sedang dipindah."""
    windows: dict[int, list[CoachAvailability]] = {}
    for window in db.scalars(
        select(CoachAvailability)
        .join(Coach, Coach.id == CoachAvailability.coach_id)
        .where(
            CoachAvailability.coach_id == coach_id,
            CoachAvailability.branch_id == branch_id,
            Coach.is_active,
        )
        .order_by(CoachAvailability.start_time)
    ):
        windows.setdefault(window.weekday, []).append(window)
    # Kalau jam buka cabang berubah, jam coach yang jatuh di luarnya tidak ditawarkan.
    hours = list(db.scalars(select(BranchHours).where(BranchHours.branch_id == branch_id)))
    busy = busy_times(db, coach_id, now, ignore)

    days: list[SlotDayOut] = []
    day, limit = day_of(now), day_of(now) + timedelta(days=60)
    while windows and len(days) < count and day < limit:
        slots = []
        for window in windows.get(day.isoweekday(), []):
            start = datetime.combine(day, window.start_time, WIB)
            closes = datetime.combine(day, window.end_time, WIB)
            while start + LENGTH <= closes:
                end = start + LENGTH
                inside = any(
                    h.weekday == day.isoweekday()
                    and h.opens_at <= start.time()
                    and end.time() <= h.closes_at
                    for h in hours
                )
                if inside and start >= now + NOTICE:
                    free = all(end <= taken_from or start >= to for taken_from, to in busy)
                    slots.append(SlotOut(starts_at=start, free=free))
                start = end
        if slots:
            days.append(SlotDayOut(day=day, slots=slots))
        day += timedelta(days=1)
    return days


def busy_times(
    db: Session, coach_id: int, now: datetime, ignore: int | None
) -> list[tuple[datetime, datetime]]:
    booked = select(PrivateSession.starts_at, PrivateSession.ends_at).where(
        PrivateSession.coach_id == coach_id,
        PrivateSession.status.in_(("held", "booked")),
        PrivateSession.ends_at > now,
    )
    if ignore is not None:
        booked = booked.where(PrivateSession.id != ignore)
    off = select(CoachTimeOff.starts_at, CoachTimeOff.ends_at).where(
        CoachTimeOff.coach_id == coach_id, CoachTimeOff.ends_at > now
    )
    return [tuple(row) for query in (booked, off) for row in db.execute(query)]


def require_free(
    db: Session,
    coach_id: int,
    branch_id: int,
    starts_at: datetime,
    now: datetime,
    ignore: int | None = None,
) -> None:
    for day in open_days(db, coach_id, branch_id, now, ignore=ignore):
        for slot in day.slots:
            if slot.starts_at == starts_at and slot.free:
                return
    raise SlotTakenError


def is_off(db: Session, session: PrivateSession) -> bool:
    return (
        db.scalar(
            select(CoachTimeOff.id)
            .where(
                CoachTimeOff.coach_id == session.coach_id,
                CoachTimeOff.starts_at < session.ends_at,
                CoachTimeOff.ends_at > session.starts_at,
            )
            .limit(1)
        )
        is not None
    )


def announce_booked(db: Session, session: PrivateSession, now: datetime) -> None:
    notify(
        db,
        user_id=session.user_id,
        kind="private_confirmed",
        about=f"{session.id}:{int(session.starts_at.timestamp())}",
        title="Private confirmed",
        body=f"Coach {session.coach.name}, {moment_text(session.starts_at)}",
        now=now,
    )


def ask_new_time(db: Session, session: PrivateSession, now: datetime) -> None:
    session.status = "needs_new_time"
    notify(
        db,
        user_id=session.user_id,
        kind="private_needs_new_time",
        about=f"{session.id}:{int(session.starts_at.timestamp())}",
        title="Pick a new time",
        body=f"Coach {session.coach.name} can’t make {moment_text(session.starts_at)}."
        " Your payment stays valid.",
        now=now,
    )


def move(db: Session, session: PrivateSession, starts_at: datetime, now: datetime) -> datetime:
    """Pindahkan ke jam lain. Mengembalikan jam sebelumnya. Baris sesi harus sudah dikunci."""
    waiting = session.status == "needs_new_time"
    if not waiting and now > session.starts_at - CHANGE_CLOSES:
        raise TooLateError
    if not waiting and starts_at == session.starts_at:
        raise SlotTakenError
    require_free(db, session.coach_id, session.branch_id, starts_at, now, ignore=session.id)
    before = session.starts_at
    try:
        with db.begin_nested():
            session.starts_at, session.ends_at = starts_at, starts_at + LENGTH
            session.status = "booked"
            db.flush()
    except IntegrityError as exc:
        raise SlotTakenError from exc
    db.add(
        PrivateSessionChange(
            private_session_id=session.id,
            old_starts_at=before,
            new_starts_at=starts_at,
            reason="coach_unavailable" if waiting else "member",
            changed_at=now,
        )
    )
    announce_booked(db, session, now)
    return before


def cancel(session: PrivateSession, now: datetime) -> None:
    if now > session.starts_at - CHANGE_CLOSES:
        raise TooLateError
    session.status = "cancelled"


def set_time_off(
    db: Session, coach_id: int, first_day, last_day, now: datetime
) -> tuple[CoachTimeOff, int]:
    """Coach libur. Sesi yang sudah dipesan di tanggal itu meminta jam baru."""
    off = CoachTimeOff(
        coach_id=coach_id,
        starts_at=start_of(first_day),
        ends_at=start_of(last_day + timedelta(days=1)),
    )
    db.add(off)
    db.flush()
    affected = db.scalars(
        select(PrivateSession)
        .where(
            PrivateSession.coach_id == coach_id,
            PrivateSession.status == "booked",
            PrivateSession.starts_at < off.ends_at,
            PrivateSession.ends_at > off.starts_at,
            PrivateSession.starts_at > now,
        )
        .with_for_update()
    ).all()
    for session in affected:
        ask_new_time(db, session, now)
    return off, len(affected)
