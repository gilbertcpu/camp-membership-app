"""Semua tabel. Aturan yang dijaga langsung oleh PostgreSQL (tidak bertumpuk, jam buka, dan
CHECK) ditulis di migrations/versions/0003_desain_baru.py.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

TZ = DateTime(timezone=True)


class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(Text)
    whatsapp: Mapped[str | None] = mapped_column(String(30))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))

    hours: Mapped[list["BranchHours"]] = relationship(
        order_by="(BranchHours.weekday, BranchHours.opens_at)"
    )


class BranchHours(Base):
    """Satu baris per blok buka. Hari dengan jam istirahat punya dua baris."""

    __tablename__ = "branch_hours"
    __table_args__ = (UniqueConstraint("branch_id", "weekday", "opens_at", name="uq_branch_hours"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"))
    weekday: Mapped[int]  # 1 = Senin ... 7 = Minggu
    opens_at: Mapped[time]
    closes_at: Mapped[time]


class GymClass(Base):
    """Jadwal mingguan. Hanya informasi: tanpa coach, kuota, atau booking."""

    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    category: Mapped[str] = mapped_column(String(10))
    discipline: Mapped[str] = mapped_column(String(40))
    weekday: Mapped[int]
    start_time: Mapped[time]
    end_time: Mapped[time]
    note: Mapped[str | None] = mapped_column(String(60))


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("google_sub", name="uq_users_google_sub"),
        UniqueConstraint("qr_secret", name="uq_users_qr_secret"),
        Index("uq_users_email", text("lower(email)"), unique=True),
        Index("ix_users_phone", "phone"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(30))
    photo_url: Mapped[str | None] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(String(255))  # kosong: hanya lewat Google
    google_sub: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10), default="member")
    # admin hanya mengelola satu cabang; owner melihat semua cabang.
    admin_branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"))
    # Kunci untuk membuat QR yang berganti tiap 30 detik. Tidak pernah dikirim ke browser.
    qr_secret: Mapped[str] = mapped_column(String(64))
    remind_package_7d: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    remind_package_1d: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    remind_private_1d: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    remind_private_2h: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    # Hasil scan terakhir, supaya HP member ikut menampilkan "You're in" atau alasan penolakan.
    last_scan: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(TZ)


class EmailToken(Base):
    """Tautan lewat email: lupa password dan konfirmasi alamat baru."""

    __tablename__ = "email_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_email_tokens_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64))  # tautannya sendiri tidak disimpan
    new_email: Mapped[str | None] = mapped_column(String(254))
    expires_at: Mapped[datetime] = mapped_column(TZ)
    used_at: Mapped[datetime | None] = mapped_column(TZ)


class PushSubscription(Base):
    """Disiapkan untuk notifikasi ke HP. Belum dipakai oleh kode."""

    __tablename__ = "push_subscriptions"
    __table_args__ = (UniqueConstraint("endpoint", name="uq_push_subscriptions_endpoint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(Text)
    keys: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class Package(Base):
    """Jenis paket. Harganya ada di BranchPackage karena berbeda per cabang."""

    __tablename__ = "packages"
    __table_args__ = (UniqueConstraint("id", "track", name="uq_packages_track"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    category: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    sessions_per_period: Mapped[int]
    period_unit: Mapped[str] = mapped_column(String(10))  # 30_hari, bulan, atau sesi
    period_count: Mapped[int] = mapped_column(default=1)
    group_size: Mapped[int] = mapped_column(default=1)
    price_group: Mapped[str | None] = mapped_column(String(10))  # private: striking atau mma
    sort_order: Mapped[int] = mapped_column(default=0)
    # Paket Kids mengantre terpisah dari Regular, Visit, dan Unlimited.
    track: Mapped[str] = mapped_column(
        String(10),
        Computed(
            "case category when 'kids' then 'kids' when 'private' then 'private' else 'class' end",
            persisted=True,
        ),
    )


class BranchPackage(Base):
    __tablename__ = "branch_packages"
    __table_args__ = (
        UniqueConstraint("branch_id", "package_id"),
        UniqueConstraint("id", "branch_id", name="uq_branch_packages_branch"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"))
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id"))
    price: Mapped[int]  # rupiah
    is_active: Mapped[bool] = mapped_column(default=True)

    branch: Mapped[Branch] = relationship()
    package: Mapped[Package] = relationship()


class Payment(Base):
    """Satu baris per checkout, dibuat saat member menggeser "Slide to pay"."""

    __tablename__ = "payments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["branch_package_id", "branch_id"],
            ["branch_packages.id", "branch_packages.branch_id"],
            name="fk_payments_branch_package",
        ),
        UniqueConstraint("provider_ref", name="uq_payments_provider_ref"),
        UniqueConstraint("receipt_no", name="uq_payments_receipt_no"),
        UniqueConstraint("id", "user_id", "branch_id", name="uq_payments_owner"),
        # Satu checkout terbuka per member: ketukan ganda tidak membuat dua tagihan, dan satu
        # member tidak bisa menahan banyak jam coach sekaligus.
        Index(
            "uq_payments_one_open",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_payments_user_time", "user_id", "created_at"),
        Index("ix_payments_branch_time", "branch_id", "created_at"),
        Index("ix_payments_expiry", "expires_at", postgresql_where=text("status = 'pending'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    branch_id: Mapped[int]
    branch_package_id: Mapped[int]
    amount: Mapped[int]  # harga saat checkout; tidak ikut berubah kalau harga paket berubah
    method: Mapped[str] = mapped_column(String(10))  # qris atau va; front_desk hanya data lama
    status: Mapped[str] = mapped_column(String(10), default="pending")
    provider_ref: Mapped[str | None] = mapped_column(String(100))
    pay_code: Mapped[str | None] = mapped_column(Text)  # isi QRIS atau nomor VA
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(
        TZ, server_default=text("now() + interval '10 minutes'")
    )
    closed_at: Mapped[datetime | None] = mapped_column(TZ)  # saat lunas, lewat waktu, atau batal
    receipt_no: Mapped[str | None] = mapped_column(String(20))
    confirmed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # data lama

    user: Mapped[User] = relationship(foreign_keys=[user_id])
    branch_package: Mapped[BranchPackage] = relationship()
    private_session: Mapped["PrivateSession | None"] = relationship(
        back_populates="payment", foreign_keys="PrivateSession.payment_id", viewonly=True
    )
    membership: Mapped["Membership | None"] = relationship(
        foreign_keys="Membership.payment_id",
        primaryjoin="Payment.id == foreign(Membership.payment_id)",
        viewonly=True,
    )


class PaymentEvent(Base):
    """Semua kabar dari penyedia pembayaran, disimpan sebelum diproses."""

    __tablename__ = "payment_events"
    __table_args__ = (UniqueConstraint("event_id", name="uq_payment_events_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"), index=True)
    event_id: Mapped[str] = mapped_column(String(100))  # kabar yang sama dua kali diabaikan
    kind: Mapped[str] = mapped_column(String(40))
    amount: Mapped[int | None]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    is_late: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    received_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class ReceiptCounter(Base):
    __tablename__ = "receipt_counters"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    last_no: Mapped[int]


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        ForeignKeyConstraint(
            ["package_id", "track"],
            ["packages.id", "packages.track"],
            name="fk_memberships_package",
        ),
        ForeignKeyConstraint(
            ["payment_id", "user_id", "branch_id"],
            ["payments.id", "payments.user_id", "payments.branch_id"],
            name="fk_memberships_payment",
        ),
        UniqueConstraint("id", "user_id", "branch_id", name="uq_memberships_owner"),
        Index("ix_memberships_branch_end", "branch_id", "ends_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"))
    package_id: Mapped[int]
    track: Mapped[str] = mapped_column(String(10))
    # unique: satu pembayaran tidak bisa mengaktifkan paket dua kali.
    payment_id: Mapped[int] = mapped_column(unique=True)
    starts_on: Mapped[date]
    ends_on: Mapped[date]  # hari terakhir paket bisa dipakai
    used_up_on: Mapped[date | None]  # hari sesi terakhir terpakai

    branch: Mapped[Branch] = relationship(viewonly=True)
    package: Mapped[Package] = relationship(
        foreign_keys="Membership.package_id",
        primaryjoin="Membership.package_id == Package.id",
        viewonly=True,
    )


class Discipline(Base):
    __tablename__ = "disciplines"
    __table_args__ = (UniqueConstraint("name", name="uq_disciplines_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40))
    price_group: Mapped[str] = mapped_column(String(10))


class BranchDiscipline(Base):
    __tablename__ = "branch_disciplines"

    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), primary_key=True)
    discipline_id: Mapped[int] = mapped_column(ForeignKey("disciplines.id"), primary_key=True)


class Coach(Base):
    __tablename__ = "coaches"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    photo_url: Mapped[str | None] = mapped_column(Text)
    bio: Mapped[str | None] = mapped_column(Text)
    record: Mapped[str | None] = mapped_column(Text)
    # Disembunyikan, bukan dihapus, supaya riwayatnya tetap ada.
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))

    disciplines: Mapped[list[Discipline]] = relationship(
        secondary="coach_disciplines", order_by="Discipline.id"
    )
    availability: Mapped[list["CoachAvailability"]] = relationship(
        order_by="(CoachAvailability.weekday, CoachAvailability.start_time)"
    )


class CoachDiscipline(Base):
    __tablename__ = "coach_disciplines"

    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id"), primary_key=True)
    discipline_id: Mapped[int] = mapped_column(ForeignKey("disciplines.id"), primary_key=True)


class CoachAvailability(Base):
    """Jam mingguan coach untuk private, per cabang. Ditawarkan per 60 menit."""

    __tablename__ = "coach_availability"
    __table_args__ = (
        UniqueConstraint("coach_id", "weekday", "start_time", name="uq_coach_availability"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id"))
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"))
    weekday: Mapped[int]
    start_time: Mapped[time]
    end_time: Mapped[time]


class CoachTimeOff(Base):
    __tablename__ = "coach_time_off"
    __table_args__ = (Index("ix_coach_time_off_coach_end", "coach_id", "ends_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id"))
    starts_at: Mapped[datetime] = mapped_column(TZ)
    ends_at: Mapped[datetime] = mapped_column(TZ)

    coach: Mapped[Coach] = relationship()


class PrivateSession(Base):
    """Satu sesi private. held = menunggu bayar, released = tidak jadi dibayar."""

    __tablename__ = "private_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["payment_id", "user_id", "branch_id"],
            ["payments.id", "payments.user_id", "payments.branch_id"],
            name="fk_private_sessions_payment",
        ),
        UniqueConstraint("payment_id", name="uq_private_sessions_payment"),
        UniqueConstraint("id", "user_id", "branch_id", name="uq_private_sessions_owner"),
        Index("ix_private_sessions_user", "user_id", "starts_at"),
        Index("ix_private_sessions_branch", "branch_id", "starts_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"))
    coach_id: Mapped[int] = mapped_column(ForeignKey("coaches.id"))
    discipline_id: Mapped[int] = mapped_column(ForeignKey("disciplines.id"))
    starts_at: Mapped[datetime] = mapped_column(TZ)
    ends_at: Mapped[datetime] = mapped_column(TZ)
    status: Mapped[str] = mapped_column(String(20), default="held", server_default="held")

    payment: Mapped[Payment] = relationship(
        foreign_keys="PrivateSession.payment_id",
        primaryjoin="PrivateSession.payment_id == Payment.id",
        viewonly=True,
    )
    user: Mapped[User] = relationship(viewonly=True)
    branch: Mapped[Branch] = relationship(viewonly=True)
    coach: Mapped[Coach] = relationship(viewonly=True)
    discipline: Mapped[Discipline] = relationship(viewonly=True)


class PrivateSessionChange(Base):
    __tablename__ = "private_session_changes"
    __table_args__ = (Index("ix_private_session_changes_session", "private_session_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    private_session_id: Mapped[int] = mapped_column(ForeignKey("private_sessions.id"))
    old_starts_at: Mapped[datetime] = mapped_column(TZ)
    new_starts_at: Mapped[datetime] = mapped_column(TZ)
    reason: Mapped[str] = mapped_column(String(20))
    changed_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class Checkin(Base):
    """Satu baris = satu sesi terpakai. Sisa sesi selalu dihitung dari tabel ini."""

    __tablename__ = "checkins"
    __table_args__ = (
        # Paketnya wajib milik member ini DAN berlaku di cabang ini.
        ForeignKeyConstraint(
            ["membership_id", "user_id", "branch_id"],
            ["memberships.id", "memberships.user_id", "memberships.branch_id"],
            name="fk_checkins_membership",
        ),
        ForeignKeyConstraint(
            ["private_session_id", "user_id", "branch_id"],
            ["private_sessions.id", "private_sessions.user_id", "private_sessions.branch_id"],
            name="fk_checkins_private",
        ),
        Index("ix_checkins_membership_time", "membership_id", "checked_in_at"),
        Index("ix_checkins_user_time", "user_id", "checked_in_at"),
        Index("ix_checkins_branch_time", "branch_id", "checked_in_at"),
        Index(
            "uq_checkins_private_once",
            "private_session_id",
            unique=True,
            postgresql_where=text("cancelled_at is null"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"))
    membership_id: Mapped[int | None]
    private_session_id: Mapped[int | None]
    method: Mapped[str | None] = mapped_column(String(10))  # qr atau search
    checked_in_at: Mapped[datetime] = mapped_column(TZ)
    checked_in_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(TZ)
    cancelled_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"))  # kosong = semua
    title: Mapped[str] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    ends_at: Mapped[datetime] = mapped_column(TZ, index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class Notification(Base):
    """Isi layar Reminders."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_notifications_dedupe"),
        Index("ix_notifications_user_sent", "user_id", "sent_at"),
        Index(
            "ix_notifications_queue",
            "scheduled_for",
            postgresql_where=text("sent_at is null and cancelled_at is null"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(120))  # pengingat yang sama tidak dobel
    scheduled_for: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(TZ)
    cancelled_at: Mapped[datetime | None] = mapped_column(TZ)
