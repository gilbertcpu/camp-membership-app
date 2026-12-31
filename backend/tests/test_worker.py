"""Pengingat dan penutupan checkout oleh worker, plus data awal."""

from sqlalchemy import delete, func, select

from app import clock
from app.models import Coach, CoachAvailability, GymClass, Notification, Payment
from app.seed import seed_catalog
from app.worker import run_once


def kinds(db) -> list[str]:
    return list(db.scalars(select(Notification.kind).order_by(Notification.id)))


def test_pengingat_paket(db, at, member, buy):
    at("2026-12-01 10:00")
    buy(member, "regular-black")
    db.execute(delete(Notification))
    db.commit()
    for moment in ("2026-12-22 10:00", "2026-12-23 08:59"):
        run_once(at(moment))
    assert kinds(db) == []
    run_once(at("2026-12-23 09:00"))
    run_once(at("2026-12-23 15:00"))
    assert kinds(db) == ["package_ends_7d"]  # sekali saja
    shown = member.get("/api/me/notifications").json()[0]
    assert shown["title"] == "Your package ends in 7 days"
    assert shown["body"] == "Regular Black, Branch A. 8 sessions left."
    run_once(at("2026-12-29 09:00"))
    assert kinds(db) == ["package_ends_7d", "package_ends_1d"]


def test_pengingat_dimatikan_atau_sudah_diperpanjang(db, at, member, buy, make_user, login):
    at("2026-12-01 10:00")
    buy(member, "regular-black")
    off = {f"remind_{k}": False for k in ("package_7d", "package_1d", "private_1d", "private_2h")}
    assert member.put("/api/me/reminders", json=off).json()["remind_package_7d"] is False
    renewed = login(make_user("Yoga"))
    buy(renewed, "regular-black")
    buy(renewed, "regular-black")
    db.execute(delete(Notification))
    db.commit()
    run_once(at("2026-12-23 09:00"))
    assert kinds(db) == []


def test_pengingat_private(db, at, member, buy, pick):
    at("2026-12-04 17:00")
    buy(member, "private-striking-1", private=pick("Adi", "Boxing", "2026-12-07 10:30"))
    session = member.get("/api/me/profile").json()["privates"][0]["id"]
    db.execute(delete(Notification))
    db.commit()
    run_once(at("2026-12-06 10:00"))
    assert kinds(db) == []
    run_once(at("2026-12-06 10:30"))
    assert kinds(db) == ["private_1d"]
    # Dipindah ke lusa: pengingatnya dibuat lagi untuk jam yang baru.
    at("2026-12-06 11:00")
    moved = {"starts_at": "2026-12-08T10:30:00+07:00"}
    assert member.post(f"/api/private/{session}/move", json=moved).status_code == 200
    run_once(at("2026-12-07 10:30"))
    run_once(at("2026-12-08 08:30"))
    run_once(at("2026-12-08 08:31"))
    assert kinds(db) == ["private_1d", "private_confirmed", "private_1d", "private_2h"]
    shown = member.get("/api/me/notifications").json()[0]
    assert shown["title"] == "Private in 2 hours"
    assert "until 09:30" in shown["body"]


def test_worker_menutup_checkout(db, at, member, item):
    at("2026-12-04 17:00")
    body = {"branch_package_id": item("visit").id, "method": "va"}
    member.post("/api/checkouts", json=body)
    assert run_once(at("2026-12-04 17:09")) == (0, 0)
    assert run_once(at("2026-12-04 17:12")) == (1, 0)
    payment = db.scalar(select(Payment))
    assert payment.status == "expired"
    assert payment.closed_at.astimezone(clock.WIB).strftime("%H:%M") == "17:10"


def test_jadwal_sesuai_poster(member, branches):
    for branch in branches.values():
        rows = member.get(f"/api/branches/{branch.id}/classes").json()
        assert [sum(c["weekday"] == d for c in rows) for d in range(1, 8)] == [6, 7, 7, 7, 7, 5, 0]
        kids = [(c["weekday"], c["start_time"]) for c in rows if c["category"] == "kids"]
        assert kids == [(3, "16:00:00"), (6, "10:00:00")]
        sparring = [(c["weekday"], c["discipline"]) for c in rows if "Sparring" in c["discipline"]]
        assert sparring == [(2, "Sparring"), (4, "Sparring"), (5, "Sparring MMA")]


def test_harga_per_cabang(member, branches):
    prices = {}
    for code, branch in branches.items():
        items = member.get(f"/api/branches/{branch.id}/packages").json()
        prices[code] = {i["package"]["code"]: i["price"] for i in items}
    assert (prices["A"]["regular-gray"], prices["B"]["regular-gray"]) == (425_000, 450_000)
    assert prices["A"]["unlimited-1-tahun"] == prices["B"]["unlimited-1-tahun"] == 7_000_000


def test_seed_tidak_menimpa_yang_sudah_ada(db, branches):
    db.execute(delete(GymClass).where(GymClass.weekday != 1))
    db.execute(delete(CoachAvailability).where(CoachAvailability.weekday == 6))
    db.scalar(select(Coach).where(Coach.name == "Adi")).name = "Adi Baru"
    branches["A"].address = "Jl. Asli No. 1"
    db.commit()
    before = db.scalar(select(func.count(CoachAvailability.id)))
    seed_catalog(db)
    db.commit()
    assert db.scalar(select(func.count(GymClass.id))) == 12
    assert db.scalar(select(func.count(CoachAvailability.id))) == before
    assert db.scalar(select(func.count(Coach.id))) == 5
    db.refresh(branches["A"])
    assert branches["A"].address == "Jl. Asli No. 1"
