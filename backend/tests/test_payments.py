"""Checkout 10 menit, bukti bayar, dan kabar dari penyedia pembayaran."""

import hashlib
import hmac
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from app.models import Membership, Payment, PaymentEvent, PrivateSession
from app.payments import Simulation


@pytest.fixture
def checkout(item):
    def run(client, package="regular-black", method="qris", private=None, status=201):
        body = {
            "branch_package_id": item(package).id,
            "method": method,
            "private": private,
        }
        response = client.post("/api/checkouts", json=body)
        assert response.status_code == status, response.text
        return response.json()

    return run


@pytest.fixture
def webhook(owner):
    def run(event: dict, secret: str | None = None):
        body = json.dumps(event).encode()
        key = (secret or os.environ["PAYMENT_WEBHOOK_SECRET"]).encode()
        headers = {
            "X-Signature": hmac.new(key, body, hashlib.sha256).hexdigest(),
            "Content-Type": "application/json",
        }
        return owner.post("/api/webhooks/payments", content=body, headers=headers).status_code

    return run


def test_checkout_lalu_lunas(at, member, checkout):
    at("2026-12-24 17:05")
    opened = checkout(member)
    assert (opened["status"], opened["amount"]) == ("pending", 650_000)
    assert opened["pay_code"]
    assert member.get("/api/me/profile").json()["memberships"] == []
    paid = member.post(f"/api/payments/{opened['id']}/check").json()
    assert (paid["status"], paid["receipt_no"]) == ("paid", "PAY-261224-0001")
    assert paid["membership"]["ends_on"] == "2027-01-22"


def test_tertutup_setelah_10_menit(at, member, checkout):
    at("2026-12-24 17:00")
    opened = checkout(member)
    at("2026-12-24 17:09:59")
    assert member.get(f"/api/payments/{opened['id']}").json()["status"] == "pending"
    at("2026-12-24 17:10:01")
    assert member.post(f"/api/payments/{opened['id']}/check").json()["status"] == "expired"
    assert member.get("/api/me/profile").json()["memberships"] == []


def test_geser_dua_kali_hanya_membuat_satu_checkout(db, at, member, checkout):
    at("2026-12-24 17:00")
    with ThreadPoolExecutor(8) as pool:
        ids = {row["id"] for row in pool.map(lambda _: checkout(member), range(8))}
    assert len(ids) == 1
    other = checkout(member, method="va")  # ganti cara bayar: yang lama ditutup
    assert other["id"] not in ids and other["pay_code"].isdigit()
    statuses = db.execute(select(Payment.id, Payment.status).order_by(Payment.id)).all()
    assert [s for _, s in statuses] == ["cancelled", "pending"]


def test_batal(at, member, checkout, make_user, login):
    at("2026-12-24 17:00")
    opened = checkout(member)
    stranger = login(make_user("Yoga"))
    for action in ("cancel", "check"):
        assert stranger.post(f"/api/payments/{opened['id']}/{action}").status_code == 404
    assert member.post(f"/api/payments/{opened['id']}/cancel").json()["status"] == "cancelled"
    assert member.post(f"/api/payments/{opened['id']}/check").json()["status"] == "cancelled"


def test_harga_di_checkout_tidak_ikut_berubah(at, member, owner, checkout, item):
    at("2026-12-24 17:00")
    opened = checkout(member, "regular-gold")
    owner.patch(f"/api/admin/branch-packages/{item('regular-gold').id}", json={"price": 900_000})
    assert member.get(f"/api/payments/{opened['id']}").json()["amount"] == 775_000
    assert checkout(member, "regular-gold")["amount"] == 900_000


def test_webhook(db, at, member, checkout, webhook):
    at("2026-12-24 17:00")
    ref = db.scalar(select(Payment.provider_ref).where(Payment.id == checkout(member)["id"]))
    paid = {"event_id": "ev-1", "ref": ref, "status": "paid", "amount": 650_000}
    assert webhook(paid, secret="salah") == 401
    assert webhook(paid | {"event_id": "ev-0", "amount": 1}) == 204  # uangnya tidak pas
    assert db.scalar(select(func.count(Membership.id))) == 0
    with ThreadPoolExecutor(6) as pool:
        assert set(pool.map(lambda _: webhook(paid), range(6))) == {204}
    assert webhook(paid | {"event_id": "ev-2"}) == 204
    assert db.scalar(select(func.count(Membership.id))) == 1
    assert db.scalar(select(func.count(PaymentEvent.id))) == 3


def test_dibayar_tepat_waktu_tapi_kabarnya_terlambat(db, at, member, checkout, webhook):
    at("2026-12-24 17:00")
    opened = checkout(member)
    ref = db.scalar(select(Payment.provider_ref))
    at("2026-12-24 17:15")
    assert member.get(f"/api/payments/{opened['id']}").json()["status"] == "expired"
    paid = {"event_id": "ev-1", "ref": ref, "status": "paid", "amount": 650_000}
    assert webhook(paid | {"paid_at": "2026-12-24T17:09:59+07:00"}) == 204
    assert member.get(f"/api/payments/{opened['id']}").json()["status"] == "paid"
    assert len(member.get("/api/me/profile").json()["memberships"]) == 1
    assert db.scalar(select(PaymentEvent.is_late)) is False


@pytest.mark.parametrize("paid_at", ["2026-12-24T17:10:01+07:00", None])
def test_dibayar_setelah_10_menit_ditolak(db, at, member, checkout, webhook, paid_at):
    at("2026-12-24 17:00")
    opened = checkout(member, method="va")
    ref = db.scalar(select(Payment.provider_ref))
    at("2026-12-24 17:10:05")
    # Kabarnya sampai sebelum worker sempat menutup checkout-nya.
    paid = {"event_id": "ev-1", "ref": ref, "status": "paid", "amount": 650_000}
    assert webhook(paid | {"paid_at": paid_at}) == 204
    assert member.get(f"/api/payments/{opened['id']}").json()["status"] == "expired"
    assert member.get("/api/me/profile").json()["memberships"] == []
    assert db.scalar(select(PaymentEvent.is_late)) is True


def test_checkout_batal_mematikan_tagihannya(db, at, member, checkout, webhook, monkeypatch):
    dead = []
    monkeypatch.setattr(Simulation, "expire_charge", lambda _, payment: dead.append(payment.id))
    at("2026-12-24 17:00")
    first = checkout(member)
    second = checkout(member, method="va")  # ganti cara bayar: QR yang lama ikut mati
    at("2026-12-24 17:02")
    member.post(f"/api/payments/{second['id']}/cancel")
    assert dead == [first["id"], second["id"]]

    # Dibayar setelah batal: ditolak. Telanjur dibayar sebelum tombol batal ditekan: tetap sah.
    ref = db.scalar(select(Payment.provider_ref).where(Payment.id == second["id"]))
    paid = {"event_id": "ev-1", "ref": ref, "status": "paid", "amount": 650_000}
    at("2026-12-24 17:05")
    assert webhook(paid | {"paid_at": "2026-12-24T17:03:00+07:00"}) == 204
    assert member.get(f"/api/payments/{second['id']}").json()["status"] == "cancelled"
    assert webhook(paid | {"event_id": "ev-2", "paid_at": "2026-12-24T17:01:00+07:00"}) == 204
    assert member.get(f"/api/payments/{second['id']}").json()["status"] == "paid"


def test_kabar_terlambat_dan_jam_coach_sudah_diambil(
    db, at, member, checkout, webhook, pick, make_user, login, buy
):
    at("2026-12-04 17:00")
    slot = pick("Adi", "Muay Thai", "2026-12-07 10:30")
    opened = checkout(member, "private-striking-1", private=slot)
    ref = db.scalar(select(Payment.provider_ref))
    at("2026-12-04 17:15")
    buy(login(make_user("Yoga")), "private-striking-1", private=slot)
    paid = {"event_id": "ev-1", "ref": ref, "status": "paid", "amount": 300_000}
    webhook(paid | {"paid_at": "2026-12-04T17:09:00+07:00"})
    late = member.get(f"/api/payments/{opened['id']}").json()
    assert (late["status"], late["private"]["status"]) == ("paid", "needs_new_time")
    booked = select(func.count(PrivateSession.id)).where(PrivateSession.status == "booked")
    assert db.scalar(booked) == 1


def test_private_dan_paket_tidak_tertukar(member, checkout, pick):
    checkout(member, "private-mma-1", status=422)
    checkout(member, private=pick("Adi", "Boxing", "2026-12-07 10:30"), status=422)


def test_pembayaran_dimatikan(member, checkout, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "payment_provider", "off")
    checkout(member, status=503)


def test_daftar_pembayaran_admin_hari_ini(at, member, owner, buy, checkout, branches):
    at("2026-12-23 17:00")
    buy(member, "visit")
    at("2026-12-24 10:00")
    buy(member, "regular-black")
    member.post(f"/api/payments/{checkout(member, 'visit')['id']}/cancel")
    checkout(member, "visit")  # masih menunggu, tidak ikut
    rows = owner.get(f"/api/admin/branches/{branches['A'].id}/payments").json()
    assert {(r["name"], r["status"]) for r in rows} == {
        ("Regular Black", "paid"),
        ("Visit", "cancelled"),
    }
    assert len(member.get("/api/payments").json()) == 4
