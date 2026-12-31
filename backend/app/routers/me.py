"""Akun, QR, dan isi layar Home, Profile, dan Reminders."""

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response
from sqlalchemy import delete, func, or_, select, update

from app import clock, payments
from app.config import get_settings
from app.deps import CurrentUser, Db
from app.mailer import send_mail
from app.memberships import describe, lock_user, status_of, user_memberships
from app.models import (
    Announcement,
    Branch,
    Checkin,
    EmailToken,
    Membership,
    Notification,
    Package,
    Payment,
    PrivateSession,
    PushSubscription,
)
from app.presenters import checkin_out, private_out, user_out
from app.routers.auth import find_by_email, new_email_token, start_session
from app.schemas import (
    AnnouncementOut,
    BranchOut,
    NotificationOut,
    PasswordIn,
    PhotoIn,
    ProfileIn,
    ProfileOut,
    ProfileSavedOut,
    QrOut,
    RemindersIn,
    UserOut,
)
from app.security import (
    COOKIE_NAME,
    QR_SECONDS,
    hash_password,
    new_qr_secret,
    qr_code,
    verify_password,
)

router = APIRouter(prefix="/me", tags=["member"])


@router.get("/profile", response_model=ProfileOut)
def profile(user: CurrentUser, db: Db) -> ProfileOut:
    now = clock.now()
    valid = (Checkin.user_id == user.id, Checkin.cancelled_at.is_(None))
    rows = db.execute(
        select(Checkin, Branch, Package.name)
        .join(Branch, Branch.id == Checkin.branch_id)
        .outerjoin(Membership, Membership.id == Checkin.membership_id)
        .outerjoin(Package, Package.id == Membership.package_id)
        .where(*valid)
        .order_by(Checkin.checked_in_at.desc())
        .limit(20)
    )
    privates = db.scalars(
        select(PrivateSession)
        .where(
            PrivateSession.user_id == user.id,
            or_(
                PrivateSession.status == "needs_new_time",
                (PrivateSession.status == "booked") & (PrivateSession.ends_at > now),
            ),
        )
        .order_by(PrivateSession.starts_at)
    )
    return ProfileOut(
        total_checkins=db.scalar(select(func.count(Checkin.id)).where(*valid)),
        memberships=[describe(db, m, clock.day_of(now)) for m in user_memberships(db, user.id)],
        privates=[private_out(p, now) for p in privates],
        checkins=[
            checkin_out(checkin, name or "Private", BranchOut.model_validate(branch))
            for checkin, branch, name in rows
        ],
    )


@router.get("/qr", response_model=QrOut)
def qr(user: CurrentUser) -> QrOut:
    now = clock.now()
    return QrOut(
        code=qr_code(user, now), seconds_left=QR_SECONDS - int(now.timestamp()) % QR_SECONDS
    )


@router.get("/last-scan")
def last_scan(user: CurrentUser) -> dict[str, Any] | None:
    """Ditanyakan berulang oleh layar Check-in selama QR-nya terbuka."""
    return user.last_scan


@router.get("/notifications", response_model=list[NotificationOut])
def notifications(user: CurrentUser, db: Db) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == user.id, Notification.sent_at.is_not(None))
            .order_by(Notification.sent_at.desc(), Notification.id.desc())
            .limit(30)
        )
    )


@router.get("/announcements", response_model=list[AnnouncementOut])
def announcements(user: CurrentUser, db: Db) -> list[Announcement]:
    """Yang sedang tayang untuk member ini. Pengumuman cabang hanya untuk member cabang itu."""
    now = clock.now()
    branches = {
        m.branch_id
        for m in user_memberships(db, user.id)
        if status_of(m, clock.day_of(now)) in ("active", "upcoming", "used_up")
    }
    return list(
        db.scalars(
            select(Announcement)
            .where(Announcement.starts_at <= now, Announcement.ends_at > now)
            .where(or_(Announcement.branch_id.is_(None), Announcement.branch_id.in_(branches)))
            .order_by(Announcement.starts_at.desc())
        )
    )


@router.put("/reminders", response_model=UserOut)
def set_reminders(data: RemindersIn, user: CurrentUser, db: Db) -> UserOut:
    for name, value in data.model_dump().items():
        setattr(user, name, value)
    db.commit()
    return user_out(user)


@router.put("", response_model=ProfileSavedOut)
def save_profile(
    data: ProfileIn, user: CurrentUser, tasks: BackgroundTasks, db: Db
) -> ProfileSavedOut:
    user.name, user.phone = data.name, data.phone
    sent_to = None
    if data.email != user.email.lower():
        if find_by_email(db, data.email) is not None:
            raise HTTPException(409, "Another account already uses this email.")
        # Alamat baru baru berlaku setelah tautannya dibuka.
        db.execute(
            update(EmailToken)
            .where(
                EmailToken.user_id == user.id,
                EmailToken.purpose == "change_email",
                EmailToken.used_at.is_(None),
            )
            .values(used_at=clock.now())
        )
        token = new_email_token(db, user, "change_email", timedelta(days=1), data.email)
        link = f"{get_settings().public_url.rstrip('/')}/confirm-email#{token}"
        tasks.add_task(
            send_mail,
            data.email,
            "Confirm your new email",
            f"Hi {user.name},\n\nOpen this link to use this address for your camp account."
            f" It works for 1 day.\n\n{link}",
        )
        sent_to = data.email
    db.commit()
    return ProfileSavedOut(user=user_out(user), email_sent_to=sent_to)


@router.put("/photo", response_model=UserOut)
def save_photo(data: PhotoIn, user: CurrentUser, db: Db) -> UserOut:
    user.photo_url = data.photo
    db.commit()
    return user_out(user)


@router.put("/password", response_model=UserOut)
def change_password(data: PasswordIn, user: CurrentUser, response: Response, db: Db) -> UserOut:
    if user.password_hash and not verify_password(data.current or "", user.password_hash):
        raise HTTPException(400, "Your current password is wrong.")
    user.password_hash = hash_password(data.password)
    db.commit()
    start_session(response, user)  # perangkat lain keluar, yang ini tetap masuk
    return user_out(user)


@router.delete("", status_code=204)
def delete_account(user: CurrentUser, response: Response, db: Db) -> None:
    """Hapus semua yang menunjukkan siapa orangnya. Catatan uang tetap ada tanpa nama."""
    if user.role != "member":
        raise HTTPException(409, "Admin accounts can’t be deleted here.")
    now = clock.now()
    user = lock_user(db, user.id)
    pending = db.scalar(
        select(Payment)
        .where(Payment.user_id == user.id, Payment.status == "pending")
        .with_for_update()
    )
    if pending is not None:
        payments.close(db, pending, "cancelled", now)
    db.execute(
        update(PrivateSession)
        .where(
            PrivateSession.user_id == user.id,
            PrivateSession.status.in_(("booked", "needs_new_time")),
            PrivateSession.ends_at > now,
        )
        .values(status="cancelled")
    )
    for table in (Notification, EmailToken, PushSubscription):
        db.execute(delete(table).where(table.user_id == user.id))
    user.name = "Deleted member"
    user.email = user.phone = user.photo_url = user.password_hash = user.google_sub = None
    user.last_scan = None
    user.qr_secret = new_qr_secret()
    user.deleted_at = now
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
