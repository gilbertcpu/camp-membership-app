"""Checkout: dibuka saat member menggeser "Slide to pay", tertutup sendiri setelah 10 menit.

QR dan nomor VA ikut kedaluwarsa di penyedia pembayaran, jadi setelah itu tidak bisa dibayar lagi.
Yang menentukan adalah jam member membayar, bukan jam kabarnya sampai ke sini:

- Dibayar sebelum batas, kabarnya terlambat: tetap sah. Untuk private, jamnya dipakai kalau masih
  kosong; kalau tidak, member memilih jam baru dengan coach yang sama.
- Dibayar setelah batas: tidak mengaktifkan apa pun. Kabarnya disimpan dengan `is_late` untuk
  diperiksa manual, karena seharusnya sudah ditolak oleh penyedia.
"""

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import memberships, private
from app.clock import day_of
from app.config import get_settings
from app.models import BranchPackage, Payment, PaymentEvent, PrivateSession
from app.schemas import PrivatePickIn

TIME_TO_PAY = timedelta(minutes=60)
log = logging.getLogger(__name__)


class Provider(Protocol):
    """Yang harus disediakan penyedia pembayaran sungguhan, misalnya Midtrans atau Xendit."""

    def create_charge(self, payment: Payment) -> tuple[str, str]:
        """Buat tagihan. Mengembalikan (id tagihan di penyedia, isi QRIS atau nomor VA).

        Batas waktunya wajib diisi dengan `payment.expires_at`, supaya QR dan VA mati di 10 menit.
        Midtrans: `custom_expiry` dengan `order_time` = `created_at`, `expiry_duration` 10, dan
        `unit` minute. Xendit: `expires_at`.
        """

    def expire_charge(self, payment: Payment) -> None:
        """Matikan QR atau VA sebelum waktunya, karena checkout-nya dibatalkan."""

    def is_paid(self, payment: Payment) -> bool:
        """Tanyakan ke penyedia apakah tagihan ini sudah dibayar."""


class Simulation:
    """Tidak ada uang sungguhan. Tagihan dianggap lunas begitu member menekan "I've paid"."""

    def create_charge(self, payment: Payment) -> tuple[str, str]:
        ref = f"sim-{payment.id}-{secrets.token_hex(4)}"
        if payment.method == "va":
            return ref, "0000" + "".join(secrets.choice("0123456789") for _ in range(12))
        return ref, f"SIMULASI BUKAN QRIS ASLI {ref}"

    def expire_charge(self, payment: Payment) -> None:
        pass  # tidak ada tagihan sungguhan yang perlu dimatikan

    def is_paid(self, payment: Payment) -> bool:
        return True


class PaymentsOffError(Exception):
    pass


def get_provider() -> Provider:
    if get_settings().payment_provider == "simulasi":
        return Simulation()
    raise PaymentsOffError


def close(db: Session, payment: Payment, status: str, at: datetime) -> None:
    """Tutup checkout yang tidak dibayar dan buka lagi jam coach-nya."""
    payment.status, payment.closed_at = status, at
    session = db.scalar(select(PrivateSession).where(PrivateSession.payment_id == payment.id))
    if session is not None and session.status == "held":
        session.status = "released"
    db.flush()


def cancel(db: Session, payment: Payment, now: datetime) -> None:
    close(db, payment, "cancelled", now)
    try:
        get_provider().expire_charge(payment)
    except PaymentsOffError:
        pass


def close_expired(db: Session, now: datetime) -> int:
    rows = db.scalars(
        select(Payment)
        .where(Payment.status == "pending", Payment.expires_at <= now)
        .with_for_update(skip_locked=True)
    ).all()
    for payment in rows:
        close(db, payment, "expired", payment.expires_at)
    return len(rows)


def open_checkout(
    db: Session,
    *,
    user_id: int,
    item: BranchPackage,
    method: str,
    now: datetime,
    pick: PrivatePickIn | None = None,
) -> Payment:
    provider = get_provider()
    memberships.lock_user(db, user_id)
    close_expired(db, now)
    current = db.scalar(
        select(Payment)
        .where(Payment.user_id == user_id, Payment.status == "pending")
        .with_for_update()
    )
    if current is not None:
        held = current.private_session
        same_slot = (held is None and pick is None) or (
            held is not None
            and pick is not None
            and (held.coach_id, held.discipline_id, held.starts_at)
            == (pick.coach_id, pick.discipline_id, pick.starts_at)
        )
        if (
            (current.branch_package_id, current.method, current.amount)
            == (item.id, method, item.price)
        ) and same_slot:
            return current  # geser dua kali: pakai checkout yang sama
        cancel(db, current, now)

    if pick is not None:
        private.require_free(db, pick.coach_id, item.branch_id, pick.starts_at, now)
    payment = Payment(
        user_id=user_id,
        branch_id=item.branch_id,
        branch_package_id=item.id,
        amount=item.price,
        method=method,
        status="pending",
        created_at=now,
        expires_at=now + TIME_TO_PAY,
    )
    db.add(payment)
    db.flush()
    if pick is not None:
        db.add(
            PrivateSession(
                payment_id=payment.id,
                user_id=user_id,
                branch_id=item.branch_id,
                coach_id=pick.coach_id,
                discipline_id=pick.discipline_id,
                starts_at=pick.starts_at,
                ends_at=pick.starts_at + private.LENGTH,
                status="held",
            )
        )
        try:
            db.flush()  # dua member di jam yang sama: database hanya menerima satu
        except IntegrityError as exc:
            raise private.SlotTakenError from exc
    payment.provider_ref, payment.pay_code = provider.create_charge(payment)
    db.flush()
    return payment


def next_receipt_no(db: Session, now: datetime) -> str:
    day = day_of(now)
    number = db.scalar(
        text(
            "insert into receipt_counters (day, last_no) values (:day, 1)"
            " on conflict (day) do update set last_no = receipt_counters.last_no + 1"
            " returning last_no"
        ),
        {"day": day},
    )
    return f"PAY-{day:%y%m%d}-{number:04d}"


def settle(db: Session, payment: Payment, now: datetime) -> None:
    """Uangnya sudah masuk. Aman dipanggil berkali-kali untuk pembayaran yang sama."""
    user = memberships.lock_user(db, payment.user_id)
    db.refresh(payment, with_for_update=True)
    if payment.status == "paid" or user.deleted_at is not None:
        return
    on_time = payment.status == "pending"
    payment.receipt_no = next_receipt_no(db, now)
    payment.status, payment.closed_at = "paid", now
    db.flush()

    session = db.scalar(select(PrivateSession).where(PrivateSession.payment_id == payment.id))
    if session is None:
        memberships.activate(db, payment, now)
        return
    if session.starts_at <= now or private.is_off(db, session) or not book(db, session, on_time):
        private.ask_new_time(db, session, now)
    else:
        private.announce_booked(db, session, now)
    db.flush()


def book(db: Session, session: PrivateSession, on_time: bool) -> bool:
    """Kalau kabar lunasnya terlambat, jamnya bisa saja sudah diambil orang lain."""
    if on_time:
        session.status = "booked"
        return True
    try:
        with db.begin_nested():
            session.status = "booked"
            db.flush()
    except IntegrityError:
        db.refresh(session)
        return False
    return True


def deadline(payment: Payment) -> datetime:
    """Saat terakhir tagihan ini boleh dibayar."""
    return payment.closed_at if payment.status == "cancelled" else payment.expires_at


def record_event(
    db: Session,
    *,
    event_id: str,
    provider_ref: str,
    kind: str,
    amount: int | None,
    payload: dict,
    now: datetime,
    paid_at: datetime | None = None,
) -> None:
    """Catat kabar dari penyedia pembayaran, lalu lunasi kalau uangnya pas dan tepat waktu."""
    payment = db.scalar(select(Payment).where(Payment.provider_ref == provider_ref))
    is_late = payment is not None and kind == "paid" and (paid_at or now) > deadline(payment)
    event = db.execute(
        insert(PaymentEvent)
        .values(
            payment_id=payment.id if payment else None,
            event_id=event_id,
            kind=kind,
            amount=amount,
            payload=payload,
            is_late=is_late,
        )
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(PaymentEvent.id)
    ).first()
    if event is None or payment is None or kind != "paid" or amount != payment.amount:
        return
    if is_late:
        log.warning("Pembayaran %s dibayar setelah ditutup. Periksa di penyedia.", payment.id)
        return
    settle(db, payment, now)


def ask_provider(db: Session, payment: Payment, now: datetime) -> None:
    """Member menekan "I've paid": tanyakan ke penyedia, jangan percaya begitu saja."""
    if payment.status != "pending" or payment.expires_at <= now:
        return
    if get_provider().is_paid(payment):
        record_event(
            db,
            event_id=f"check-{payment.provider_ref}",
            provider_ref=payment.provider_ref,
            kind="paid",
            amount=payment.amount,
            payload={"source": "status check"},
            now=now,
        )


def valid_signature(body: bytes, signature: str) -> bool:
    secret = get_settings().payment_webhook_secret
    if not secret:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode())
