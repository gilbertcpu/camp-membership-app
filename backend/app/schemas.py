import base64
import binascii
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9 \-]{8,20}$")]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
PHOTO_PREFIX = "data:image/jpeg;base64,"


def check_photo(value: str) -> str:
    """Foto profil: JPEG kecil yang sudah diperkecil oleh browser."""
    if not value.startswith(PHOTO_PREFIX):
        raise ValueError("bukan JPEG")
    try:
        data = base64.b64decode(value.removeprefix(PHOTO_PREFIX), validate=True)
    except binascii.Error as exc:
        raise ValueError("base64 rusak") from exc
    if not data.startswith(b"\xff\xd8\xff"):
        raise ValueError("bukan JPEG")
    return value


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ── Akun ──


class RegisterIn(BaseModel):
    name: Text
    email: Email
    phone: Phone
    password: Password


class LoginIn(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class ForgotIn(BaseModel):
    email: Email


class TokenIn(BaseModel):
    token: str = Field(max_length=100)


class ResetIn(TokenIn):
    password: Password


class PhoneIn(BaseModel):
    phone: Phone


class GooglePendingOut(BaseModel):
    name: str
    email: str


class UserOut(Out):
    id: int
    name: str
    email: str
    phone: str | None
    photo_url: str | None
    role: Literal["member", "admin", "owner"]
    admin_branch_id: int | None
    remind_package_7d: bool
    remind_package_1d: bool
    remind_private_1d: bool
    remind_private_2h: bool
    has_password: bool


class ProfileIn(BaseModel):
    name: Text
    phone: Phone
    email: Email


class ProfileSavedOut(BaseModel):
    user: UserOut
    email_sent_to: str | None  # alamat baru yang masih harus dikonfirmasi


class PhotoIn(BaseModel):
    photo: Annotated[str, Field(max_length=150_000), AfterValidator(check_photo)]


class PasswordIn(BaseModel):
    current: str | None = Field(default=None, max_length=128)
    password: Password


class RemindersIn(BaseModel):
    remind_package_7d: bool
    remind_package_1d: bool
    remind_private_1d: bool
    remind_private_2h: bool


# ── Katalog ──


class ConfigOut(BaseModel):
    google: bool
    payments: Literal["off", "simulasi"]


class BranchOut(Out):
    id: int
    code: str
    name: str


class HoursOut(Out):
    weekday: int
    opens_at: time
    closes_at: time


class BranchInfoOut(BranchOut):
    address: str | None
    whatsapp: str | None
    latitude: float | None
    longitude: float | None
    hours: list[HoursOut]


class PackageOut(Out):
    id: int
    code: str
    category: str
    name: str
    sessions_per_period: int
    period_unit: str
    period_count: int
    group_size: int


class BranchPackageOut(Out):
    id: int
    branch_id: int
    price: int
    package: PackageOut


class ClassOut(Out):
    id: int
    category: str
    discipline: str
    weekday: int
    start_time: time
    end_time: time
    note: str | None


class CoachOut(BaseModel):
    id: int
    name: str
    photo_url: str | None
    bio: str | None
    record: str | None
    disciplines: list[str]
    branch_ids: list[int]
    price_from: int | None


class CoachPickOut(Out):
    id: int
    name: str


class PrivatePriceOut(BaseModel):
    people: int
    branch_package_id: int
    price: int


class PrivateDisciplineOut(BaseModel):
    id: int
    name: str
    coaches: list[CoachPickOut]
    prices: list[PrivatePriceOut]


class SlotOut(BaseModel):
    starts_at: datetime
    free: bool


class SlotDayOut(BaseModel):
    day: date
    slots: list[SlotOut]


# ── Paket, private, pembayaran ──


class MembershipOut(BaseModel):
    id: int
    branch: BranchOut
    package: PackageOut
    starts_on: date
    ends_on: date
    status: Literal["active", "upcoming", "used_up", "ended"]
    sessions_total: int
    sessions_used: int
    sessions_left: int


class MovedOut(BaseModel):
    """Paket antrean yang maju karena sesi paket sebelumnya habis."""

    package_name: str
    old_starts_on: date
    old_ends_on: date
    starts_on: date
    ends_on: date


class PrivateOut(BaseModel):
    id: int
    status: Literal["held", "booked", "needs_new_time", "cancelled", "released"]
    branch: BranchOut
    coach: CoachPickOut
    discipline: str
    people: int
    paid: int
    starts_at: datetime
    ends_at: datetime
    change_until: datetime
    can_change: bool


class MoveIn(BaseModel):
    starts_at: AwareDatetime


class MoveOut(BaseModel):
    session: PrivateOut
    before: datetime


class PrivatePickIn(BaseModel):
    coach_id: int
    discipline_id: int
    starts_at: AwareDatetime


class CheckoutIn(BaseModel):
    branch_package_id: int
    method: Literal["qris", "va"]
    private: PrivatePickIn | None = None


class PaymentOut(BaseModel):
    id: int
    status: Literal["pending", "paid", "expired", "cancelled"]
    method: Literal["qris", "va", "front_desk"]
    amount: int
    name: str
    category: str
    branch: BranchOut
    member_name: str
    pay_code: str | None
    receipt_no: str | None
    created_at: datetime
    expires_at: datetime
    seconds_left: int  # dihitung server, supaya jam HP yang meleset tidak berpengaruh
    closed_at: datetime | None
    membership: MembershipOut | None
    private: PrivateOut | None


class CheckinOut(BaseModel):
    id: int
    checked_in_at: datetime
    name: str
    branch: BranchOut


class ProfileOut(BaseModel):
    total_checkins: int
    memberships: list[MembershipOut]
    privates: list[PrivateOut]
    checkins: list[CheckinOut]


class NotificationOut(Out):
    id: int
    kind: str
    title: str
    body: str
    sent_at: datetime


class AnnouncementOut(Out):
    id: int
    branch_id: int | None
    title: str
    message: str
    ends_at: datetime


# ── Check-in ──


class QrOut(BaseModel):
    code: str
    seconds_left: int


class ScanIn(BaseModel):
    branch_id: int
    # Salah satu: isi QR, atau member yang dipilih dari pencarian.
    code: str | None = Field(default=None, max_length=100)
    user_id: int | None = None
    # Diisi kalau member punya lebih dari satu pilihan, misalnya Kids dan Regular.
    membership_id: int | None = None
    private_session_id: int | None = None
    again: bool = False


class ScanOut(BaseModel):
    result: Literal[
        "ok",
        "already_in",
        "choose",
        "wrong_branch",
        "ended",
        "no_sessions",
        "no_package",
        "old_code",
        "unknown",
    ]
    at: datetime
    branch: BranchOut | None = None
    user_id: int | None = None
    member_name: str | None = None
    member_photo: str | None = None
    checkin_id: int | None = None
    membership: MembershipOut | None = None
    private: PrivateOut | None = None
    moved: MovedOut | None = None
    last_at: datetime | None = None
    can_repeat: bool = False
    choices: list[MembershipOut] = []
    private_choices: list[PrivateOut] = []


class MemberFoundOut(BaseModel):
    id: int
    name: str
    package: str | None
    status: str
    problem: bool


# ── Admin ──


class PriceIn(BaseModel):
    price: int = Field(gt=0, le=1_000_000_000)


class DoorOut(BaseModel):
    checkins_today: int


class AnnouncementIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    branch_id: int | None = None
    show_for: Literal["day", "week", "month"]


class TimeOffIn(BaseModel):
    coach_id: int
    first_day: date
    last_day: date


class TimeOffOut(BaseModel):
    id: int
    coach: CoachPickOut
    first_day: date
    last_day: date
    sessions_to_move: int = 0


class AgendaOut(BaseModel):
    session: PrivateOut
    member_name: str
    member_phone: str | None
