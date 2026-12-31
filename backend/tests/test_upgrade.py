"""Database Fase 2 yang sudah berisi data harus bisa diperbarui tanpa kehilangan apa pun."""

import os
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
import pytest
from sqlalchemy.engine import make_url

WIB = ZoneInfo("Asia/Jakarta")
BACKEND = Path(__file__).parent.parent
TODAY = datetime.now(WIB).date()


def at(day: date, clock: str = "10:00") -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), WIB)


def days(n: int) -> timedelta:
    return timedelta(days=n)


@pytest.fixture(scope="module")
def old_db():
    """Database terpisah di server tes yang sama, dibuat dengan skema Fase 2 (0002)."""
    url = make_url(os.environ["TEST_DATABASE_URL"])
    server = {"host": url.host, "port": url.port, "user": url.username, "password": url.password}
    name = "camp_upgrade_test"
    with psycopg.connect(**server, dbname=url.database, autocommit=True) as admin:
        admin.execute(f"drop database if exists {name} with (force)")
        admin.execute(f"create database {name}")

    new_url = url.set(database=name).render_as_string(hide_password=False)
    env = os.environ | {"DATABASE_URL": new_url}

    def alembic(target: str) -> None:
        command = [sys.executable, "-m", "alembic", "upgrade", target]
        subprocess.run(command, cwd=BACKEND, env=env, check=True, capture_output=True, text=True)

    alembic("0002")
    with psycopg.connect(**server, dbname=name, autocommit=True) as db:
        yield db, alembic
    with psycopg.connect(**server, dbname=url.database, autocommit=True) as admin:
        admin.execute(f"drop database if exists {name} with (force)")


def test_upgrade_dari_fase_2_membawa_semua_data(old_db):
    db, alembic = old_db

    def add(table: str, **values) -> int:
        columns, marks = ", ".join(values), ", ".join(["%s"] * len(values))
        sql = f"insert into {table} ({columns}) values ({marks}) returning id"
        return db.execute(sql, list(values.values())).fetchone()[0]

    branch = add("branches", code="A", name="Cabang A")

    def product(code, category, name, sessions, unit="30_hari", count=1, people=1, order=0):
        package = add(
            "packages", code=code, category=category, name=name, sessions_per_period=sessions,
            period_unit=unit, period_count=count, group_size=people, sort_order=order,
        )  # fmt: skip
        item = add("branch_packages", branch_id=branch, package_id=package, price=1000,
                   is_active=True)  # fmt: skip
        return package, item, count, unit

    gray = product("regular-gray", "regular", "Regular Gray", 4)
    year = product("unlimited-1-tahun", "unlimited", "Unlimited 1 tahun", 26, "bulan", 12)
    product("private-mma-2", "private", "Private MMA, 2 orang", 1, "sesi", 1, 2)

    def user(name: str, phone: str = "0812 3456 7890") -> int:
        return add("users", name=name, email=f"{name}@example.com", phone=phone,
                   password_hash=f"hash-{name}", role="member", qr_token=f"qr-{name}")  # fmt: skip

    def pay(who: int, item: int, when: datetime, status: str = "paid") -> int:
        return add("payments", user_id=who, branch_package_id=item, amount=1000, status=status,
                   created_at=when, paid_at=when if status == "paid" else None)  # fmt: skip

    def member(who: int, what, start: datetime, length: int = 30) -> int:
        package, item, _, _ = what
        bill = pay(who, item, start - timedelta(minutes=5))
        return add("memberships", user_id=who, branch_id=branch, package_id=package,
                   payment_id=bill, starts_at=start, ends_at=start + days(length))  # fmt: skip

    def come(who: int, membership: int, when: datetime, cancelled: bool = False) -> int:
        return add("checkins", user_id=who, branch_id=branch, membership_id=membership,
                   checked_in_at=when, checked_in_by_id=who,
                   cancelled_at=when if cancelled else None)  # fmt: skip

    # Paket berjalan (1 terpakai, 1 dibatalkan) dengan dua paket antrean di belakangnya.
    raka = user("raka")
    start = at(TODAY - days(10))
    raka_1 = member(raka, gray, start)
    raka_2 = member(raka, gray, start + days(30))
    raka_3 = member(raka, gray, start + days(60))
    come(raka, raka_1, start + days(1))
    come(raka, raka_1, start + days(2), cancelled=True)

    # Sesi habis, paket antreannya belum mulai.
    sinta = user("sinta")
    sinta_1 = member(sinta, gray, start)
    sinta_2 = member(sinta, gray, start + days(30))
    for n in range(4):
        come(sinta, sinta_1, start + days(n))

    # Hari pergantian: paket lama dipakai pagi, paket baru dipakai malam di tanggal yang sama.
    dimas = user("dimas")
    dimas_1 = member(dimas, gray, start - days(30))
    dimas_2 = member(dimas, gray, start)
    come(dimas, dimas_1, start - timedelta(hours=1))
    come(dimas, dimas_2, start + timedelta(hours=8))

    # Unlimited setahun: kuota bulan pertama habis, tapi paketnya belum selesai.
    yoga = user("yoga", phone="-")
    yoga_1 = member(yoga, year, at(TODAY - days(5)), 365)
    for n in range(26):
        come(yoga, yoga_1, at(TODAY - days(4), "09:00") + timedelta(minutes=n))

    pending = pay(raka, year[1], at(TODAY - days(1)), "pending")
    cancelled = pay(raka, gray[1], at(TODAY - days(1)), "cancelled")
    before = {
        table: db.execute(f"select count(*) from {table}").fetchone()[0]
        for table in ("users", "payments", "memberships", "checkins", "packages")
    }

    alembic("head")

    for table, total in before.items():
        assert db.execute(f"select count(*) from {table}").fetchone()[0] == total, table

    def dates(membership: int):
        return db.execute(
            "select starts_on, ends_on, used_up_on from memberships where id = %s", [membership]
        ).fetchone()

    def status(membership: int):
        return db.execute(
            "select sessions_left, status from membership_status where membership_id = %s",
            [membership],
        ).fetchone()

    first = TODAY - days(10)
    assert dates(raka_1) == (first, first + days(30), None)
    assert dates(raka_2) == (first + days(31), first + days(60), None)
    assert dates(raka_3) == (first + days(61), first + days(90), None)
    assert (status(raka_1), status(raka_2)) == ((3, "active"), (4, "upcoming"))

    assert dates(sinta_1) == (first, first + days(30), first + days(3))
    assert dates(sinta_2) == (TODAY, TODAY + days(29), None)
    assert (status(sinta_1), status(sinta_2)) == ((0, "used_up"), (4, "active"))

    assert dates(dimas_1) == (first - days(30), first - days(1), None)
    assert dates(dimas_2) == (first, first + days(30), None)
    assert status(dimas_2) == (3, "active")
    assert status(yoga_1) == (0, "active")

    # Akun: password tetap, kunci QR baru, dan nomor HP kosong tidak lagi ditulis "-".
    people = db.execute(
        "select name, password_hash, qr_secret, phone from users order by id"
    ).fetchall()
    assert [p[1] for p in people] == ["hash-raka", "hash-sinta", "hash-dimas", "hash-yoga"]
    assert all(not p[2].startswith("qr-") for p in people) and len({p[2] for p in people}) == 4
    assert [p[3] for p in people] == ["0812 3456 7890"] * 3 + [None]

    # Pembayaran: yang lunas dapat nomor bukti, tagihan kasir yang menggantung ditutup.
    paid = db.execute(
        "select method, receipt_no, branch_id from payments where status = 'paid'"
    ).fetchall()
    assert len(paid) == 8 and len({p[1] for p in paid}) == 8
    assert all(p[0] == "front_desk" and p[1].startswith("PAY-") and p[2] == branch for p in paid)
    closed = dict(
        db.execute(
            "select id, status from payments where id = any(%s)", [[pending, cancelled]]
        ).fetchall()
    )
    assert closed == {pending: "expired", cancelled: "cancelled"}

    names = {row[0] for row in db.execute("select name from packages")}
    assert names == {"Regular Gray", "Unlimited 1 year", "Private MMA, 2 people"}
    assert db.execute("select price_group from packages where category = 'private'").fetchone() == (
        "mma",
    )
