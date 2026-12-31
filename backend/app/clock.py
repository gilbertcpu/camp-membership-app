"""Waktu camp. Tanggal selalu dihitung di WIB, apa pun zona waktu servernya."""

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")


def now() -> datetime:
    return datetime.now(UTC)


def day_of(moment: datetime) -> date:
    return moment.astimezone(WIB).date()


def start_of(day: date) -> datetime:
    return datetime.combine(day, time(), WIB)


def day_text(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def moment_text(moment: datetime) -> str:
    local = moment.astimezone(WIB)
    return f"{day_text(local.date())}, {local:%H:%M}"
