"""Aturan paket. Semua fungsi menerima `now` atau `today` supaya mudah dites.

- Paket hanya berlaku di cabang tempat dibeli.
- 1 check-in = 1 sesi. Boleh lebih dari sekali sehari.
- Sisa sesi dihitung dari tabel checkins, tidak disimpan terpisah.
- Unlimited 1 tahun: kuota dimulai lagi setiap bulan sejak tanggal mulai.
- Hari mulai ikut dihitung: paket 30 hari yang mulai 1 Des berlaku sampai akhir 30 Des.
- Paket berlaku sampai akhir hari `ends_on`. Paket berikutnya mulai besoknya.
- Kalau sesinya habis lebih dulu, paket berikutnya maju ke hari itu juga.
- Kids mengantre terpisah dari Regular, Visit, dan Unlimited.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clock import day_of, day_text, start_of
from app.models import Checkin, Membership, Package, Payment, User
from app.notify import notify
from app.schemas import BranchOut, MembershipOut, MovedOut, PackageOut


def period_boundary(start: date, package: Package, n: int) -> date:
    """Awal periode ke-n. Dihitung dari tanggal mulai supaya tanggal 31 tidak bergeser."""
    if package.period_unit == "30_hari":
        return start + timedelta(days=30 * n)
    return start + relativedelta(months=n)


def last_day(start: date, package: Package) -> date:
    """Hari terakhir paket bisa dipakai. Hari mulai dihitung sebagai hari pertama."""
    return period_boundary(start, package, package.period_count) - timedelta(days=1)


def period_index(membership: Membership, today: date) -> int:
    index, last = 0, membership.package.period_count - 1
    while (
        index < last
        and period_boundary(membership.starts_on, membership.package, index + 1) <= today
    ):
        index += 1
    return index


def sessions_used(db: Session, membership: Membership, today: date) -> int:
    index = period_index(membership, today)
    query = select(func.count(Checkin.id)).where(
        Checkin.membership_id == membership.id,
        Checkin.cancelled_at.is_(None),
        Checkin.checked_in_at
        >= start_of(period_boundary(membership.starts_on, membership.package, index)),
    )
    if index < membership.package.period_count - 1:
        following = period_boundary(membership.starts_on, membership.package, index + 1)
        query = query.where(Checkin.checked_in_at < start_of(following))
    return db.scalar(query)


def status_of(membership: Membership, today: date) -> str:
    if membership.used_up_on is not None:
        return "used_up"
    if membership.ends_on < today:
        return "ended"
    return "upcoming" if membership.starts_on > today else "active"


def describe(db: Session, membership: Membership, today: date) -> MembershipOut:
    total = membership.package.sessions_per_period
    used = sessions_used(db, membership, today)
    return MembershipOut(
        id=membership.id,
        branch=BranchOut.model_validate(membership.branch),
        package=PackageOut.model_validate(membership.package),
        starts_on=membership.starts_on,
        ends_on=membership.ends_on,
        status=status_of(membership, today),
        sessions_total=total,
        sessions_used=used,
        sessions_left=max(total - used, 0),
    )


def user_memberships(db: Session, user_id: int) -> list[Membership]:
    return list(
        db.scalars(
            select(Membership)
            .where(Membership.user_id == user_id)
            .order_by(Membership.starts_on, Membership.id)
        )
    )


def same_queue(db: Session, membership: Membership) -> list[Membership]:
    return [
        m
        for m in user_memberships(db, membership.user_id)
        if m.branch_id == membership.branch_id
        and m.track == membership.track
        and m.id != membership.id
    ]


def lock_user(db: Session, user_id: int) -> User | None:
    """Kunci baris member sampai transaksi selesai.

    Dua scan yang masuk bersamaan ke dua replika API jadi diproses bergantian, sehingga sesi
    terakhir tidak bisa terpakai dua kali.
    """
    return db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def next_start(db: Session, user_id: int, branch_id: int, track: str, today: date) -> date:
    """Tanggal mulai kalau membeli paket sekarang."""
    start = today
    for other in user_memberships(db, user_id):
        if (other.branch_id, other.track) == (branch_id, track) and status_of(other, today) in (
            "active",
            "upcoming",
        ):
            start = max(start, other.ends_on + timedelta(days=1))
    return start


def activate(db: Session, payment: Payment, now: datetime) -> Membership:
    """Buat paket dari pembayaran yang lunas. Pemanggil harus sudah mengunci member."""
    package, today = payment.branch_package.package, day_of(now)
    start = next_start(db, payment.user_id, payment.branch_id, package.track, today)
    membership = Membership(
        user_id=payment.user_id,
        branch_id=payment.branch_id,
        package_id=package.id,
        track=package.track,
        payment_id=payment.id,
        starts_on=start,
        ends_on=last_day(start, package),
    )
    db.add(membership)
    db.flush()
    sessions = f"{package.name}, {session_count(package.sessions_per_period)}"
    until = day_text(membership.ends_on)
    if start == today:
        title, body = "Package active", f"{sessions} until {until}"
    else:
        title, body = "Next package ready", f"{sessions}, {day_text(start)} until {until}"
    notify(
        db,
        user_id=payment.user_id,
        kind="package_active",
        about=str(membership.id),
        title=title,
        body=body,
        now=now,
    )
    return membership


def session_count(n: int) -> str:
    return f"{n} session" if n == 1 else f"{n} sessions"


def line_up(queue: list[Membership], start: date) -> None:
    for membership in queue:
        # Dihitung dulu: membaca `package` bisa memicu flush saat baris ini baru setengah diubah.
        end = last_day(start, membership.package)
        membership.starts_on, membership.ends_on = start, end
        start = membership.ends_on + timedelta(days=1)


@dataclass
class Moved:
    membership: Membership
    old_starts_on: date
    old_ends_on: date

    def out(self) -> MovedOut:
        return MovedOut(
            package_name=self.membership.package.name,
            old_starts_on=self.old_starts_on,
            old_ends_on=self.old_ends_on,
            starts_on=self.membership.starts_on,
            ends_on=self.membership.ends_on,
        )


def after_session_used(db: Session, membership: Membership, now: datetime) -> Moved | None:
    """Kalau ini sesi terakhir, tutup paketnya dan majukan antreannya ke hari ini."""
    today = day_of(now)
    if period_index(membership, today) < membership.package.period_count - 1:
        return None  # kuotanya masih akan terisi lagi bulan depan
    if sessions_used(db, membership, today) < membership.package.sessions_per_period:
        return None
    membership.used_up_on = today
    queue = [m for m in same_queue(db, membership) if status_of(m, today) == "upcoming"]
    if not queue:
        return None
    first = queue[0]
    moved = Moved(first, first.starts_on, first.ends_on)
    line_up(queue, today)
    notify(
        db,
        user_id=membership.user_id,
        kind="package_moved_up",
        about=f"{first.id}:{today}",
        title="Starting sooner",
        body=f"{first.package.name} now runs {day_text(first.starts_on)}"
        f" to {day_text(first.ends_on)}",
        now=now,
    )
    return moved


class NewerCheckinError(Exception):
    """Paket berikutnya sudah dipakai, jadi check-in ini tidak bisa dibatalkan lebih dulu."""


def after_session_returned(db: Session, membership: Membership) -> None:
    """Kebalikan dari after_session_used, dipakai oleh Undo."""
    if membership.used_up_on is None:
        return
    later = [m for m in same_queue(db, membership) if m.starts_on >= membership.used_up_on]
    ids = [m.id for m in later]
    if ids and db.scalar(
        select(Checkin.id)
        .where(Checkin.membership_id.in_(ids), Checkin.cancelled_at.is_(None))
        .limit(1)
    ):
        raise NewerCheckinError
    membership.used_up_on = None
    line_up(later, membership.ends_on + timedelta(days=1))
