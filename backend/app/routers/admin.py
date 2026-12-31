import re
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import clock, door, payments, private
from app.deps import Db, Staff, check_branch_access
from app.memberships import NewerCheckinError, describe
from app.models import (
    Announcement,
    BranchPackage,
    Checkin,
    Coach,
    CoachTimeOff,
    Payment,
    PrivateSession,
    User,
)
from app.presenters import payment_out, private_out
from app.schemas import (
    AgendaOut,
    AnnouncementIn,
    AnnouncementOut,
    BranchPackageOut,
    CoachPickOut,
    DoorOut,
    MemberFoundOut,
    PaymentOut,
    PriceIn,
    ScanIn,
    ScanOut,
    TimeOffIn,
    TimeOffOut,
)
from app.security import qr_is_current, qr_user_id

router = APIRouter(prefix="/admin", tags=["admin"])
SHOW_FOR = {"day": timedelta(days=1), "week": timedelta(days=7), "month": timedelta(days=30)}


# ── Check-in ──


@router.get("/branches/{branch_id}/door", response_model=DoorOut)
def door_today(branch_id: int, staff: Staff, db: Db) -> DoorOut:
    check_branch_access(staff, branch_id)
    today = clock.start_of(clock.day_of(clock.now()))
    return DoorOut(
        checkins_today=db.scalar(
            select(func.count(Checkin.id)).where(
                Checkin.branch_id == branch_id,
                Checkin.checked_in_at >= today,
                Checkin.cancelled_at.is_(None),
            )
        )
    )


@router.post("/checkins", response_model=ScanOut)
def scan(data: ScanIn, staff: Staff, db: Db) -> ScanOut:
    check_branch_access(staff, data.branch_id)
    now, user_id = clock.now(), data.user_id
    if data.code is not None:
        user_id = qr_user_id(data.code)
        user = db.get(User, user_id) if user_id is not None else None
        current = qr_is_current(user, data.code, now) if user else None
        if current is None:
            return ScanOut(result="unknown", at=now)
        # Saat admin menekan "Check in again" atau memilih paket, QR yang tadi di-scan sudah
        # lewat 30 detik. Untuk langkah lanjutan itu admin memakai user_id.
        if not current:
            return ScanOut(result="old_code", at=now)
    if user_id is None:
        return ScanOut(result="unknown", at=now)
    result = door.check_in(
        db,
        user_id=user_id,
        branch_id=data.branch_id,
        staff_id=staff.id,
        now=now,
        method="qr" if data.code is not None else "search",
        membership_id=data.membership_id,
        private_session_id=data.private_session_id,
        again=data.again,
    )
    db.commit()
    return result


@router.post("/checkins/{checkin_id}/undo", status_code=204)
def undo_checkin(checkin_id: int, staff: Staff, db: Db) -> None:
    checkin, now = db.get(Checkin, checkin_id), clock.now()
    if checkin is None:
        raise HTTPException(404, "Check-in not found.")
    check_branch_access(staff, checkin.branch_id)
    if not door.is_today(checkin, now):
        raise HTTPException(409, "Only today’s check-ins can be undone.")
    try:
        door.undo(db, checkin, staff.id, now)
    except NewerCheckinError as exc:
        raise HTTPException(409, "Undo the newer check-in first.") from exc
    db.commit()


@router.get("/branches/{branch_id}/members", response_model=list[MemberFoundOut])
def find_members(
    branch_id: int, staff: Staff, db: Db, q: str = Query("", max_length=100)
) -> list[MemberFoundOut]:
    """Cadangan kalau QR tidak bisa di-scan. Tanpa kata kunci: yang terakhir datang."""
    check_branch_access(staff, branch_id)
    query = select(User).where(User.role == "member", User.deleted_at.is_(None))
    if text := q.strip():
        matches = [User.name.icontains(text, autoescape=True)]
        digits = re.sub(r"\D", "", text)
        if digits:
            matches.append(func.regexp_replace(User.phone, r"\D", "", "g").contains(digits))
        query = query.where(or_(*matches)).order_by(User.name)
    else:
        last = (
            select(Checkin.user_id, func.max(Checkin.checked_in_at).label("at"))
            .where(Checkin.branch_id == branch_id, Checkin.cancelled_at.is_(None))
            .group_by(Checkin.user_id)
            .subquery()
        )
        query = query.join(last, last.c.user_id == User.id).order_by(last.c.at.desc())
    return [describe_member(db, user, branch_id) for user in db.scalars(query.limit(10))]


def describe_member(db: Session, user: User, branch_id: int) -> MemberFoundOut:
    now = clock.now()
    today = clock.day_of(now)
    found = door.look(db, user.id, branch_id, now)
    about = next(iter(found.memberships), None) or found.about
    if found.privates:
        status = f"Private at {found.privates[0].starts_at.astimezone(clock.WIB):%H:%M}"
    elif found.refusal is None:
        left = describe(db, about, today).sessions_left
        status = f"{left} session left" if left == 1 else f"{left} sessions left"
    elif found.refusal == "wrong_branch":
        status = f"{about.branch.name} only"
    elif found.refusal == "ended":
        status = f"Ended {about.ends_on.day} {about.ends_on:%b}"
    else:
        status = {"no_sessions": "No sessions left", "no_package": "No package"}[found.refusal]
    return MemberFoundOut(
        id=user.id,
        name=user.name,
        package=about.package.name if about else None,
        status=status,
        problem=found.refusal is not None,
    )


# ── Pembayaran ──


@router.get("/branches/{branch_id}/payments", response_model=list[PaymentOut])
def payments_today(branch_id: int, staff: Staff, db: Db) -> list[PaymentOut]:
    """Checkout hari ini, termasuk yang tidak jadi dibayar. Yang masih menunggu tidak ikut."""
    check_branch_access(staff, branch_id)
    now = clock.now()
    if payments.close_expired(db, now):
        db.commit()
    today = clock.start_of(clock.day_of(now))
    rows = db.scalars(
        select(Payment)
        .where(
            Payment.branch_id == branch_id,
            Payment.status != "pending",
            Payment.closed_at >= today,
        )
        .order_by(Payment.closed_at.desc(), Payment.id.desc())
    )
    return [payment_out(db, p, now) for p in rows]


@router.patch("/branch-packages/{item_id}", response_model=BranchPackageOut)
def update_price(item_id: int, data: PriceIn, staff: Staff, db: Db) -> BranchPackage:
    item = db.get(BranchPackage, item_id)
    if item is None:
        raise HTTPException(404, "Package not found.")
    check_branch_access(staff, item.branch_id)
    item.price = data.price
    db.commit()
    return item


# ── Pengumuman ──


def visible_to(staff: User):
    """Admin cabang hanya mengurus pengumuman cabangnya; owner mengurus semuanya."""
    if staff.role == "owner":
        return True
    return Announcement.branch_id == staff.admin_branch_id


@router.get("/announcements", response_model=list[AnnouncementOut])
def live_announcements(staff: Staff, db: Db) -> list[Announcement]:
    return list(
        db.scalars(
            select(Announcement)
            .where(Announcement.ends_at > clock.now(), visible_to(staff))
            .order_by(Announcement.starts_at.desc())
        )
    )


@router.post("/announcements", response_model=AnnouncementOut, status_code=201)
def announce(data: AnnouncementIn, staff: Staff, db: Db) -> Announcement:
    if staff.role != "owner" and data.branch_id != staff.admin_branch_id:
        raise HTTPException(403, "You can only announce to your own branch.")
    now = clock.now()
    row = Announcement(
        branch_id=data.branch_id,
        title=data.title,
        message=data.message,
        starts_at=now,
        ends_at=now + SHOW_FOR[data.show_for],
        created_by_id=staff.id,
    )
    db.add(row)
    db.commit()
    return row


@router.post("/announcements/{announcement_id}/stop", status_code=204)
def stop_announcement(announcement_id: int, staff: Staff, db: Db) -> None:
    row = db.scalar(
        select(Announcement).where(Announcement.id == announcement_id, visible_to(staff))
    )
    if row is None:
        raise HTTPException(404, "Announcement not found.")
    row.ends_at = max(row.starts_at, min(row.ends_at, clock.now()))
    db.commit()


# ── Coach ──


def time_off_out(row: CoachTimeOff, moved: int = 0) -> TimeOffOut:
    return TimeOffOut(
        id=row.id,
        coach=CoachPickOut.model_validate(row.coach),
        first_day=clock.day_of(row.starts_at),
        last_day=clock.day_of(row.ends_at - timedelta(seconds=1)),
        sessions_to_move=moved,
    )


@router.get("/time-off", response_model=list[TimeOffOut])
def list_time_off(staff: Staff, db: Db) -> list[TimeOffOut]:
    rows = db.scalars(
        select(CoachTimeOff)
        .where(CoachTimeOff.ends_at > clock.now())
        .order_by(CoachTimeOff.starts_at)
    )
    return [time_off_out(row) for row in rows]


@router.post("/time-off", response_model=TimeOffOut, status_code=201)
def add_time_off(data: TimeOffIn, staff: Staff, db: Db) -> TimeOffOut:
    now = clock.now()
    if db.get(Coach, data.coach_id) is None:
        raise HTTPException(404, "Coach not found.")
    if data.last_day < data.first_day or data.last_day < clock.day_of(now):
        raise HTTPException(422, "Check the dates.")
    row, moved = private.set_time_off(db, data.coach_id, data.first_day, data.last_day, now)
    db.commit()
    return time_off_out(row, moved)


@router.delete("/time-off/{time_off_id}", status_code=204)
def remove_time_off(time_off_id: int, staff: Staff, db: Db) -> None:
    row = db.get(CoachTimeOff, time_off_id)
    if row is None:
        raise HTTPException(404, "Day off not found.")
    db.delete(row)
    db.commit()


@router.get("/branches/{branch_id}/private", response_model=list[AgendaOut])
def private_agenda(branch_id: int, staff: Staff, db: Db) -> list[AgendaOut]:
    """Sesi private yang akan datang di cabang ini."""
    check_branch_access(staff, branch_id)
    now = clock.now()
    rows = db.scalars(
        select(PrivateSession)
        .where(
            PrivateSession.branch_id == branch_id,
            PrivateSession.status == "booked",
            PrivateSession.ends_at > now,
        )
        .order_by(PrivateSession.starts_at)
        .limit(50)
    )
    return [
        AgendaOut(session=private_out(s, now), member_name=s.user.name, member_phone=s.user.phone)
        for s in rows
    ]
