"""Check-in di pintu: siapa yang boleh masuk, dan sesi mana yang dipakai.

Urutan pemeriksaan: cabang, masa berlaku, sisa sesi, lalu apakah baru saja check-in.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import day_of, start_of
from app.config import get_settings
from app.memberships import (
    after_session_returned,
    after_session_used,
    describe,
    lock_user,
    sessions_used,
    status_of,
    user_memberships,
)
from app.models import Branch, Checkin, Membership, PrivateSession, User
from app.presenters import private_out
from app.schemas import BranchOut, ScanOut

# Sesi private bisa dipakai masuk mulai 1 jam sebelum jamnya.
PRIVATE_EARLY = timedelta(hours=1)


@dataclass
class Look:
    """Yang bisa dipakai member di cabang ini sekarang, atau alasan ditolak."""

    memberships: list[Membership] = field(default_factory=list)
    privates: list[PrivateSession] = field(default_factory=list)
    refusal: str | None = None
    about: Membership | None = None


def look(db: Session, user_id: int, branch_id: int, now: datetime) -> Look:
    today = day_of(now)
    everything = user_memberships(db, user_id)
    here = [m for m in everything if m.branch_id == branch_id]
    current = [m for m in here if status_of(m, today) == "active"]
    found = Look(
        memberships=[
            m for m in current if sessions_used(db, m, today) < m.package.sessions_per_period
        ],
        privates=private_at_door(db, user_id, branch_id, now),
    )
    if found.memberships or found.privates:
        return found

    exhausted = current or [
        m for m in here if status_of(m, today) == "used_up" and m.ends_on >= today
    ]
    elsewhere = [m for m in everything if status_of(m, today) == "active" and m not in here]
    if exhausted:
        found.refusal, found.about = "no_sessions", exhausted[-1]
    elif elsewhere:
        found.refusal, found.about = "wrong_branch", elsewhere[0]
    elif here:
        found.refusal, found.about = "ended", max(here, key=lambda m: m.ends_on)
    else:
        found.refusal = "no_package"
    return found


def private_at_door(
    db: Session, user_id: int, branch_id: int, now: datetime
) -> list[PrivateSession]:
    used = select(Checkin.private_session_id).where(
        Checkin.private_session_id.is_not(None), Checkin.cancelled_at.is_(None)
    )
    return list(
        db.scalars(
            select(PrivateSession)
            .where(
                PrivateSession.user_id == user_id,
                PrivateSession.branch_id == branch_id,
                PrivateSession.status == "booked",
                PrivateSession.starts_at <= now + PRIVATE_EARLY,
                PrivateSession.ends_at > now,
                PrivateSession.id.not_in(used),
            )
            .order_by(PrivateSession.starts_at)
        )
    )


def check_in(
    db: Session,
    *,
    user_id: int,
    branch_id: int,
    staff_id: int,
    now: datetime,
    method: str,
    membership_id: int | None = None,
    private_session_id: int | None = None,
    again: bool = False,
) -> ScanOut:
    user = lock_user(db, user_id)
    if user is None or user.deleted_at is not None:
        return ScanOut(result="unknown", at=now)
    today = day_of(now)
    found = look(db, user.id, branch_id, now)

    def answer(result: str, about: Membership | None = None, **extra) -> ScanOut:
        return ScanOut(
            result=result,
            at=now,
            user_id=user.id,
            member_name=user.name,
            member_photo=user.photo_url,
            membership=describe(db, about, today) if about else None,
            **extra,
        )

    last = db.scalar(
        select(Checkin.checked_in_at)
        .where(Checkin.user_id == user.id, Checkin.cancelled_at.is_(None))
        .order_by(Checkin.checked_in_at.desc())
        .limit(1)
    )
    gap = timedelta(minutes=get_settings().checkin_gap_minutes)
    just_in = last if last is not None and now - last < gap else None

    if found.refusal:
        if found.refusal == "no_sessions" and just_in:
            # Ter-scan dua kali tepat setelah sesi terakhirnya: dia memang sudah masuk.
            return answer("already_in", found.about, last_at=just_in)
        refused = answer(found.refusal, found.about)
        remember(db, user, branch_id, refused)
        return refused

    membership = next((m for m in found.memberships if m.id == membership_id), None)
    private = next((p for p in found.privates if p.id == private_session_id), None)
    if membership is None and private is None:
        if len(found.memberships) + len(found.privates) > 1:
            return answer(
                "choose",
                choices=[describe(db, m, today) for m in found.memberships],
                private_choices=[private_out(p, now) for p in found.privates],
            )
        membership = next(iter(found.memberships), None)
        private = next(iter(found.privates), None)

    if just_in and not again:
        return answer(
            "already_in",
            membership,
            private=private_out(private, now) if private else None,
            last_at=just_in,
            can_repeat=True,
        )

    checkin = Checkin(
        user_id=user.id,
        branch_id=branch_id,
        membership_id=membership.id if membership else None,
        private_session_id=private.id if private else None,
        method=method,
        checked_in_at=now,
        checked_in_by_id=staff_id,
    )
    db.add(checkin)
    db.flush()
    moved = after_session_used(db, membership, now) if membership else None
    db.flush()
    accepted = answer(
        "ok",
        membership,
        private=private_out(private, now) if private else None,
        checkin_id=checkin.id,
        moved=moved.out() if moved else None,
    )
    remember(db, user, branch_id, accepted)
    return accepted


def remember(db: Session, user: User, branch_id: int, scan: ScanOut) -> None:
    """Simpan hasilnya untuk ditampilkan di HP member."""
    scan.branch = BranchOut.model_validate(db.get(Branch, branch_id))
    user.last_scan = scan.model_dump(mode="json", exclude={"member_photo", "user_id"})


def undo(db: Session, checkin: Checkin, staff_id: int, now: datetime) -> None:
    """Batalkan check-in. Sesinya kembali sendiri karena sisa sesi dihitung dari tabel ini."""
    user = lock_user(db, checkin.user_id)
    db.refresh(checkin, with_for_update=True)
    if checkin.cancelled_at is not None:
        return
    checkin.cancelled_at = now
    checkin.cancelled_by_id = staff_id
    db.flush()
    if checkin.membership_id is not None:
        after_session_returned(db, db.get(Membership, checkin.membership_id))
    if user.last_scan and user.last_scan.get("checkin_id") == checkin.id:
        user.last_scan = None


def is_today(checkin: Checkin, now: datetime) -> bool:
    return checkin.checked_in_at >= start_of(day_of(now))
