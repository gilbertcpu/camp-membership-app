"""Pekerjaan di belakang layar: menutup checkout yang lewat 10 menit dan membuat pengingat.

Dijalankan sebagai satu container sendiri: python -m app.worker
Aman kalau tidak sengaja jalan dua: setiap pengingat punya kunci unik di database.
"""

import signal
import threading
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, aliased

from app import clock
from app.clock import day_of, moment_text
from app.db import get_engine
from app.memberships import describe, session_count
from app.models import Membership, Payment, PrivateSession, PrivateSessionChange, User
from app.notify import notify
from app.payments import close_expired

EVERY_SECONDS = 30
# Pengingat paket dikirim mulai jam 9 pagi, bukan tengah malam.
MORNING_HOUR = 9


def remind_packages(db: Session, now: datetime) -> int:
    if now.astimezone(clock.WIB).hour < MORNING_HOUR:
        return 0
    today, sent = day_of(now), 0
    following = aliased(Membership)
    for days, switch, kind in (
        (7, User.remind_package_7d, "package_ends_7d"),
        (1, User.remind_package_1d, "package_ends_1d"),
    ):
        rows = db.scalars(
            select(Membership)
            .join(User, User.id == Membership.user_id)
            .where(
                Membership.ends_on == today + timedelta(days=days),
                Membership.used_up_on.is_(None),
                Membership.starts_on <= today,
                User.deleted_at.is_(None),
                switch,
                # Sudah punya paket berikutnya: tidak perlu diingatkan.
                ~select(following.id)
                .where(
                    following.user_id == Membership.user_id,
                    following.branch_id == Membership.branch_id,
                    following.track == Membership.track,
                    following.starts_on > Membership.ends_on,
                )
                .exists(),
            )
        )
        for m in rows:
            left = session_count(describe(db, m, today).sessions_left)
            sent += notify(
                db,
                user_id=m.user_id,
                kind=kind,
                about=f"{m.id}:{m.ends_on}",
                title=f"Your package ends in {days} days" if days > 1
                else "Your package ends tomorrow",
                body=f"{m.package.name}, {m.branch.name}. {left} left.",
                now=now,
            )  # fmt: skip
    return sent


def remind_privates(db: Session, now: datetime) -> int:
    sent = 0
    # Kapan jam ini dipastikan: saat dibayar, atau saat terakhir dipindah.
    settled_at = func.greatest(
        Payment.closed_at,
        select(func.max(PrivateSessionChange.changed_at))
        .where(PrivateSessionChange.private_session_id == PrivateSession.id)
        .scalar_subquery(),
    )
    for before, switch, kind in (
        (timedelta(days=1), User.remind_private_1d, "private_1d"),
        (timedelta(hours=2), User.remind_private_2h, "private_2h"),
    ):
        rows = db.scalars(
            select(PrivateSession)
            .join(User, User.id == PrivateSession.user_id)
            .join(Payment, Payment.id == PrivateSession.payment_id)
            .where(
                PrivateSession.status == "booked",
                PrivateSession.starts_at > now,
                PrivateSession.starts_at <= now + before,
                # Baru dipesan beberapa jam sebelumnya: tidak perlu "besok ada private".
                settled_at <= PrivateSession.starts_at - before,
                switch,
            )
        )
        for s in rows:
            if kind == "private_1d" and s.starts_at <= now + timedelta(hours=2):
                continue
            title = "Private in 2 hours" if kind == "private_2h" else "Private tomorrow"
            until = (s.starts_at - timedelta(hours=1)).astimezone(clock.WIB)
            sent += notify(
                db,
                user_id=s.user_id,
                kind=kind,
                about=f"{s.id}:{int(s.starts_at.timestamp())}",
                title=title,
                body=f"Coach {s.coach.name}, {moment_text(s.starts_at)}, {s.branch.name}."
                f" You can still change the time until {until:%H:%M}.",
                now=now,
            )
    return sent


def run_once(now: datetime) -> tuple[int, int]:
    with Session(get_engine()) as db:
        closed = close_expired(db, now)
        db.commit()
        reminders = remind_packages(db, now) + remind_privates(db, now)
        db.commit()
    return closed, reminders


def main() -> None:
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())
    print("Worker jalan.", flush=True)
    while not stop.is_set():
        try:
            closed, reminders = run_once(clock.now())
            if closed or reminders:
                print(f"{closed} checkout ditutup, {reminders} pengingat dibuat.", flush=True)
        except SQLAlchemyError as exc:
            print(f"Database bermasalah, dicoba lagi: {exc}", flush=True)
        stop.wait(EVERY_SECONDS)


if __name__ == "__main__":
    main()
