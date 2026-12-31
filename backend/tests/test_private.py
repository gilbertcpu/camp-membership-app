"""Sesi private: jam yang ditawarkan, rebutan jam, pindah, batal, dan coach libur."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from app import clock
from app.models import Coach, PrivateSession, PrivateSessionChange


def hours(days: list[dict], day: str) -> dict[str, bool]:
    from datetime import datetime

    slots = next((d["slots"] for d in days if d["day"] == day), [])
    return {
        datetime.fromisoformat(s["starts_at"]).astimezone(clock.WIB).strftime("%H:%M"): s["free"]
        for s in slots
    }


@pytest.fixture
def slots(member, branches, db):
    def get(coach: str = "Adi", branch: str = "A") -> list[dict]:
        coach_id = db.scalar(select(Coach.id).where(Coach.name == coach))
        return member.get(f"/api/branches/{branches[branch].id}/coaches/{coach_id}/slots").json()

    return get


def test_jam_mengikuti_jam_buka(at, slots):
    at("2026-12-04 21:00")  # Jumat malam
    days = slots()
    assert [d["day"] for d in days[:3]] == ["2026-12-05", "2026-12-07", "2026-12-08"]
    assert list(hours(days, "2026-12-05")) == [
        "08:30", "09:30", "10:30", "11:30", "12:30", "13:30", "14:30",
    ]  # fmt: skip
    assert list(hours(days, "2026-12-07")) == [
        "08:30", "09:30", "10:30", "11:30",
        "14:30", "15:30", "16:30", "17:30", "18:30", "19:30",
    ]  # fmt: skip
    assert "2026-12-06" not in {d["day"] for d in days}
    at("2026-12-07 14:00")
    assert next(iter(hours(slots(), "2026-12-07"))) == "15:30"  # paling cepat 1 jam lagi


def test_coach_hanya_di_cabang_dan_harinya(at, slots):
    at("2026-12-04 21:00")
    assert {d["day"] for d in slots("Dewi", "B")}.isdisjoint({d["day"] for d in slots("Dewi")})
    assert slots("Fajar", "A") == []


def test_pilihan_per_cabang(member, branches):
    def names(code: str) -> dict:
        rows = member.get(f"/api/branches/{branches[code].id}/private").json()
        return {r["name"]: [c["name"] for c in r["coaches"]] for r in rows}

    striking_a, mma = ["Adi", "Dewi", "Bima"], ["Bima", "Reza"]
    assert names("A") == {"Boxing": striking_a, "Muay Thai": striking_a, "MMA": mma}
    assert names("B")["Grappling"] == mma
    assert names("B")["Boxing"] == ["Dewi", "Bima", "Fajar"]


def test_jam_yang_sama_hanya_untuk_satu_member(at, make_user, login, item, pick, db, slots):
    at("2026-12-04 17:00")
    body = {
        "branch_package_id": item("private-striking-2").id,
        "method": "qris",
        "private": pick("Adi", "Boxing", "2026-12-07 10:30"),
    }
    clients = [login(make_user(f"Member {n}")) for n in range(6)]
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda c: c.post("/api/checkouts", json=body).status_code, clients))
    assert sorted(codes) == [201] + [409] * 5
    assert hours(slots(), "2026-12-07")["10:30"] is False
    at("2026-12-04 17:11")  # tidak dibayar: jamnya terbuka lagi
    assert hours(slots(), "2026-12-07")["10:30"] is True
    assert db.scalar(select(PrivateSession.status)) == "released"


@pytest.mark.parametrize(
    "coach,discipline,package,when,status",
    [
        ("Adi", "MMA", "private-mma-1", "2026-12-07 10:30", 422),  # Adi tidak mengajar MMA
        ("Reza", "Grappling", "private-mma-1", "2026-12-07 10:30", 422),  # hanya di Branch B
        ("Adi", "Boxing", "private-mma-1", "2026-12-07 10:30", 422),  # harga kelompok lain
        ("Adi", "Boxing", "private-striking-1", "2026-12-07 13:00", 409),  # istirahat
        ("Adi", "Boxing", "private-striking-1", "2026-12-06 10:30", 409),  # Minggu
        ("Adi", "Boxing", "private-striking-1", "2026-12-07 10:45", 409),
        ("Fajar", "Boxing", "private-striking-1", "2026-12-07 10:30", 409),
    ],
)
def test_pilihan_yang_ditolak(at, member, item, pick, coach, discipline, package, when, status):
    at("2026-12-04 17:00")
    body = {
        "branch_package_id": item(package).id,
        "method": "qris",
        "private": pick(coach, discipline, when),
    }
    assert member.post("/api/checkouts", json=body).status_code == status


@pytest.fixture
def booked(at, member, buy, pick):
    at("2026-12-04 17:00")
    bill = buy(member, "private-striking-1", private=pick("Adi", "Muay Thai", "2026-12-07 10:30"))
    return bill["private"]["id"]


def move(client, session_id: int, when: str):
    from datetime import datetime

    moment = datetime.fromisoformat(when).replace(tzinfo=clock.WIB).isoformat()
    return client.post(f"/api/private/{session_id}/move", json={"starts_at": moment})


def test_pindah_berkali_kali_sampai_1_jam_sebelumnya(db, at, member, booked):
    assert move(member, booked, "2026-12-07 10:30").status_code == 409  # jam yang sama
    assert move(member, booked, "2026-12-07 11:30").status_code == 200
    assert move(member, booked, "2026-12-08 08:30").status_code == 200
    assert db.scalar(select(func.count(PrivateSessionChange.id))) == 2
    at("2026-12-08 07:30")
    assert member.get(f"/api/private/{booked}").json()["can_change"] is True
    at("2026-12-08 07:31")
    assert member.get(f"/api/private/{booked}").json()["can_change"] is False
    assert move(member, booked, "2026-12-08 11:30").status_code == 409
    assert member.post(f"/api/private/{booked}/cancel").status_code == 409


def test_batal_membuka_jamnya_tanpa_pengembalian_uang(member, booked, slots):
    assert hours(slots(), "2026-12-07")["10:30"] is False
    assert member.post(f"/api/private/{booked}/cancel").json()["status"] == "cancelled"
    assert hours(slots(), "2026-12-07")["10:30"] is True
    assert member.get("/api/payments").json()[0]["status"] == "paid"
    assert move(member, booked, "2026-12-08 08:30").status_code == 409


def test_sesi_orang_lain_tidak_terlihat(booked, make_user, login):
    other = login(make_user("Yoga"))
    assert other.get(f"/api/private/{booked}").status_code == 404
    assert move(other, booked, "2026-12-08 08:30").status_code == 404


def test_coach_libur(db, at, member, owner, booked, slots):
    adi = db.scalar(select(Coach.id).where(Coach.name == "Adi"))
    day = {"coach_id": adi, "first_day": "2026-12-07", "last_day": "2026-12-07"}
    assert member.post("/api/admin/time-off", json=day).status_code == 403
    assert owner.post("/api/admin/time-off", json=day).json()["sessions_to_move"] == 1
    assert member.get("/api/me/notifications").json()[0]["title"] == "Pick a new time"
    assert set(hours(slots(), "2026-12-07").values()) == {False}

    session = member.get("/api/me/profile").json()["privates"][0]
    assert (session["status"], session["can_change"]) == ("needs_new_time", True)
    assert member.post(f"/api/private/{booked}/cancel").status_code == 409
    at("2026-12-07 12:00")  # jam lamanya sudah lewat, tetap boleh memilih jam baru
    assert move(member, booked, "2026-12-08 08:30").json()["session"]["status"] == "booked"
    assert db.scalar(select(PrivateSessionChange.reason)) == "coach_unavailable"


def test_check_in_private_tidak_memotong_paket(at, member, buy, booked, scan):
    at("2026-12-07 09:00")
    buy(member, "regular-gray")
    assert scan()["membership"]["sessions_left"] == 3  # masih terlalu pagi untuk private
    at("2026-12-07 10:20")
    asked = scan()
    assert (asked["result"], len(asked["private_choices"])) == ("choose", 1)
    done = scan(private_session_id=booked)
    assert (done["result"], done["private"]["id"]) == ("ok", booked)
    package = member.get("/api/me/profile").json()["memberships"][0]
    assert package["sessions_left"] == 3
    at("2026-12-07 11:00")
    assert scan()["result"] == "ok"  # sesi private sudah dipakai, jadi langsung memakai paket


def test_agenda_admin(owner, branches, booked):
    rows = owner.get(f"/api/admin/branches/{branches['A'].id}/private").json()
    assert [(r["member_name"], r["session"]["coach"]["name"]) for r in rows] == [
        ("Raka Pratama", "Adi")
    ]
    assert owner.get(f"/api/admin/branches/{branches['B'].id}/private").json() == []
