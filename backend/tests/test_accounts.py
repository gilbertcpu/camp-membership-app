"""Akun: daftar, login, Google, lupa password, ubah profil, hapus akun, dan hak akses."""

import base64
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import google
from app.main import app
from app.models import EmailToken, Notification, Payment, User
from app.routers import auth, me
from tests.conftest import PASSWORD

PERSON = {"name": "Sinta Lestari", "email": "Sinta@Example.com", "phone": "0812-3456-7890"}


@pytest.fixture
def mails(monkeypatch):
    sent: list[tuple[str, str]] = []
    for module in (auth, me):
        monkeypatch.setattr(module, "send_mail", lambda to, subject, body: sent.append((to, body)))
    return sent


def token_in(mail: tuple[str, str]) -> str:
    return re.search(r"#(\S+)", mail[1]).group(1)


def test_daftar(db):
    client = TestClient(app)
    created = client.post("/api/auth/register", json=PERSON | {"password": "password-aman"})
    assert created.status_code == 201
    assert created.json()["email"] == "sinta@example.com"
    assert not {"password_hash", "qr_secret", "google_sub"} & created.json().keys()
    assert client.get("/api/auth/me").json()["name"] == "Sinta Lestari"
    again = TestClient(app).post(
        "/api/auth/register", json=PERSON | {"email": "SINTA@example.com", "password": "x" * 8}
    )
    assert again.status_code == 409


def test_daftar_tidak_bisa_memilih_role(db):
    body = PERSON | {"password": "password-aman", "role": "owner"}
    assert TestClient(app).post("/api/auth/register", json=body).json()["role"] == "member"


def test_login_salah_dan_cookie_palsu(raka):
    client = TestClient(app)
    for email in (raka.email, "tidak.ada@example.com"):
        response = client.post("/api/auth/login", json={"email": email, "password": "salah-total"})
        assert (response.status_code, response.json()["detail"]) == (
            401,
            "Wrong email or password.",
        )
    client.cookies.set("camp_session", "bukan.token.asli")
    assert client.get("/api/auth/me").status_code == 401


def test_lupa_password(db, raka, member, mails):
    client = TestClient(app)
    for email in ("tidak.ada@example.com", raka.email, raka.email):
        assert client.post("/api/auth/forgot-password", json={"email": email}).status_code == 204
    assert [to for to, _ in mails] == [raka.email]  # satu email, walau diminta dua kali
    body = {"token": token_in(mails[0]), "password": "password-baru"}
    assert client.post("/api/auth/reset-password", json=body).status_code == 200
    assert client.post("/api/auth/reset-password", json=body).status_code == 410
    assert member.get("/api/auth/me").status_code == 401  # perangkat lama keluar
    assert client.get("/api/auth/me").status_code == 200


def test_tautan_lupa_password_kedaluwarsa(db, raka, mails):
    client = TestClient(app)
    client.post("/api/auth/forgot-password", json={"email": raka.email})
    db.scalar(select(EmailToken)).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    body = {"token": token_in(mails[0]), "password": "password-baru"}
    assert client.post("/api/auth/reset-password", json=body).status_code == 410


def test_ganti_password(member, raka, login):
    other = login(raka)
    wrong = {"current": "salah", "password": "password-baru"}
    assert member.put("/api/me/password", json=wrong).status_code == 400
    right = {"current": PASSWORD, "password": "password-baru"}
    assert member.put("/api/me/password", json=right).status_code == 200
    assert member.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401


def test_ganti_email_harus_dikonfirmasi(member, raka, mails, make_user):
    taken = make_user("Yoga").email
    data = {"name": "Raka P", "phone": "+62 811 1111 1111", "email": "baru@example.com"}
    assert member.put("/api/me", json=data | {"email": taken}).status_code == 409
    saved = member.put("/api/me", json=data).json()
    assert (saved["user"]["name"], saved["user"]["email"]) == ("Raka P", raka.email)
    assert saved["email_sent_to"] == mails[0][0] == "baru@example.com"
    assert (
        member.post("/api/auth/confirm-email", json={"token": token_in(mails[0])}).status_code
        == 204
    )
    assert member.get("/api/auth/me").json()["email"] == "baru@example.com"


def test_foto(member):
    jpeg = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0data").decode()
    assert member.put("/api/me/photo", json={"photo": jpeg}).json()["photo_url"] == jpeg
    svg = "data:image/svg+xml;base64,PHN2Zz4="
    html = "data:image/jpeg;base64," + base64.b64encode(b"<html>").decode()
    for bad in (svg, html, "https://example.com/x.jpg", jpeg + "x" * 150_000):
        assert member.put("/api/me/photo", json={"photo": bad}).status_code == 422


def test_hapus_akun(db, at, member, owner, raka, buy, pick, mails):
    at("2026-12-04 17:00")
    buy(member, "regular-black")
    buy(member, "private-striking-1", private=pick("Adi", "Boxing", "2026-12-07 10:30"))
    qr = member.get("/api/me/qr").json()["code"]
    assert member.delete("/api/me").status_code == 204
    assert member.get("/api/auth/me").status_code == 401

    db.expire_all()
    user = db.get(User, raka.id)
    assert (user.name, user.email, user.phone) == ("Deleted member", None, None)
    assert db.scalar(select(func.count(Notification.id))) == 0
    assert db.scalar(select(func.count(Payment.id))) == 2  # catatan uang tetap ada
    assert owner.get("/api/admin/branches/1/private").json() == []
    scan = {"branch_id": 1, "code": qr}
    assert owner.post("/api/admin/checkins", json=scan).json()["result"] == "unknown"
    # Emailnya bisa dipakai mendaftar lagi.
    body = {"name": "Raka", "email": "raka.pratama@example.com", "phone": "081234567890"}
    again = TestClient(app).post("/api/auth/register", json=body | {"password": "password-aman"})
    assert again.status_code == 201
    assert owner.delete("/api/me").status_code == 409


# ── Google ──


@pytest.fixture
def via_google(monkeypatch, db):
    """Jalani alur Google sampai kembali ke aplikasi. Hanya server Google yang dipalsukan."""

    def run(client: TestClient, tamper: str | None = None, **changes) -> str:
        start = client.get("/api/auth/google/start", follow_redirects=False)
        query = parse_qs(urlparse(start.headers["location"]).query)
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "id-tes.apps.googleusercontent.com",
            "sub": "google-123",
            "email": "sinta@example.com",
            "email_verified": True,
            "name": "Sinta Lestari",
            "nonce": query["nonce"][0],
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        } | changes
        monkeypatch.setattr(
            google, "exchange_code", lambda code: jwt.encode(claims, "kunci-google-" * 4, "HS256")
        )
        back = client.get(
            "/api/auth/google/callback",
            params={"code": "x", "state": tamper or query["state"][0]},
            follow_redirects=False,
        )
        return back.headers["location"]

    return run


def test_google_akun_baru_diminta_nomor_hp(via_google):
    client = TestClient(app)
    assert via_google(client) == "/signup?google=1"
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/google/pending").json()["email"] == "sinta@example.com"
    done = client.post("/api/auth/google/finish", json={"phone": "081234567890"})
    assert (done.status_code, done.json()["has_password"]) == (201, False)
    assert client.get("/api/auth/me").status_code == 200
    assert via_google(TestClient(app)) == "/"  # berikutnya langsung masuk


def test_google_dengan_email_yang_sudah_punya_akun(db, via_google, raka, member):
    client = TestClient(app)
    assert via_google(client, email=raka.email.upper()) == "/"
    assert client.get("/api/auth/me").json()["id"] == raka.id
    # Yang masuk dengan password lama dikeluarkan: emailnya terbukti milik orang Google ini.
    assert member.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize(
    "changes",
    [
        {"aud": "aplikasi-lain"},
        {"iss": "https://jahat.example"},
        {"nonce": "lain"},
        {"email_verified": False},
        {"exp": datetime(2020, 1, 1, tzinfo=UTC)},
        {"tamper": "state-lain"},
    ],
)
def test_google_yang_tidak_beres_ditolak(via_google, changes):
    client = TestClient(app)
    assert via_google(client, **changes) == "/login?google=failed"
    assert client.get("/api/auth/google/pending").status_code == 410


# ── Hak akses ──


def test_hak_akses(raka, member, make_user, login, item, branches):
    a, b = branches["A"].id, branches["B"].id
    admin_a = login(make_user("Admin A", role="admin", branch_id=a))
    assert TestClient(app).get("/api/me/profile").status_code == 401
    for path in ("door", "payments", "members", "private"):
        assert TestClient(app).get(f"/api/admin/branches/{a}/{path}").status_code == 401
        assert member.get(f"/api/admin/branches/{a}/{path}").status_code == 403
        assert admin_a.get(f"/api/admin/branches/{a}/{path}").status_code == 200
        assert admin_a.get(f"/api/admin/branches/{b}/{path}").status_code == 403
    price = f"/api/admin/branch-packages/{item('visit', 'B').id}"
    assert admin_a.patch(price, json={"price": 1}).status_code == 403
    scan = {"branch_id": b, "user_id": raka.id}
    assert admin_a.post("/api/admin/checkins", json=scan).status_code == 403


def test_pengumuman(at, member, owner, buy, make_user, login, branches):
    a, b = branches["A"].id, branches["B"].id
    at("2026-12-24 10:00")
    buy(member, "regular-black", "A")
    text = {"title": "Closed on Fri 1 Jan.", "message": "Back on Sat 2 Jan.", "show_for": "week"}

    def titles(client) -> int:
        return len(client.get("/api/me/announcements").json())

    everyone = owner.post("/api/admin/announcements", json=text).json()
    owner.post("/api/admin/announcements", json=text | {"branch_id": b})
    assert titles(member) == 1
    owner.post("/api/admin/announcements", json=text | {"branch_id": a, "show_for": "day"})
    assert titles(member) == 2
    assert titles(login(make_user("Baru"))) == 1

    admin_a = login(make_user("Admin A", role="admin", branch_id=a))
    assert admin_a.post("/api/admin/announcements", json=text).status_code == 403
    stop = f"/api/admin/announcements/{everyone['id']}/stop"
    assert admin_a.post(stop).status_code == 404
    assert owner.post(stop).status_code == 204
    assert titles(member) == 1
    at("2026-12-25 10:01")
    assert titles(member) == 0


def test_ready():
    assert TestClient(app).get("/api/ready").json() == {"status": "ready"}


def test_health_menyebut_versi():
    assert TestClient(app).get("/api/health").json() == {"status": "ok", "version": "dev"}


def test_metrics_mencatat_pola_alamat(branches):
    client = TestClient(app)
    client.get(f"/api/branches/{branches['A'].id}/classes")
    text = client.get("/metrics").text
    assert 'route="/branches/{branch_id}/classes",status="200"' in text
    assert "/api/health" not in text
