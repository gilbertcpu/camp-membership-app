"""Tes memakai PostgreSQL sungguhan, karena yang diuji termasuk penguncian baris.

Semua tabel di database tes DIKOSONGKAN, jadi nama databasenya wajib diakhiri `_test`.
"""

import os
from datetime import datetime
from pathlib import Path

import pytest

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
if not TEST_URL.split("?")[0].endswith("_test"):
    pytest.exit("Isi TEST_DATABASE_URL dengan database yang namanya diakhiri _test.", 2)
os.environ["DATABASE_URL"] = TEST_URL
os.environ["SECRET_KEY"] = "kunci-khusus-tes-" + "x" * 32
os.environ["COOKIE_SECURE"] = "false"
os.environ["PAYMENT_PROVIDER"] = "simulasi"
os.environ["PAYMENT_WEBHOOK_SECRET"] = "kunci-webhook-tes-" + "x" * 32
os.environ["GOOGLE_CLIENT_ID"] = "id-tes.apps.googleusercontent.com"
os.environ["GOOGLE_CLIENT_SECRET"] = "rahasia-google-tes"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import clock  # noqa: E402
from app.db import Base, get_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Branch, BranchPackage, Coach, Discipline, Package, User  # noqa: E402
from app.security import hash_password, new_qr_secret  # noqa: E402
from app.seed import seed_catalog  # noqa: E402

PASSWORD = "rahasia-tes-123"
PASSWORD_HASH = hash_password(PASSWORD)


@pytest.fixture(scope="session", autouse=True)
def schema():
    command.upgrade(Config(Path(__file__).parent.parent / "alembic.ini"), "head")


@pytest.fixture
def db(schema):
    with Session(get_engine(), expire_on_commit=False) as session:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        session.execute(text(f"truncate {tables} restart identity cascade"))
        seed_catalog(session)
        session.commit()
        yield session


@pytest.fixture
def branches(db) -> dict[str, Branch]:
    return {b.code: b for b in db.scalars(select(Branch))}


@pytest.fixture
def make_user(db):
    def make(name: str, role: str = "member", branch_id: int | None = None) -> User:
        user = User(
            name=name,
            email=f"{name.lower().replace(' ', '.')}@example.com",
            phone="081234567890",
            password_hash=PASSWORD_HASH,
            role=role,
            admin_branch_id=branch_id,
            qr_secret=new_qr_secret(),
        )
        db.add(user)
        db.commit()
        return user

    return make


@pytest.fixture
def login(db):
    def make(user: User) -> TestClient:
        client = TestClient(app)
        response = client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
        assert response.status_code == 200
        return client

    return make


@pytest.fixture
def item(db, branches):
    def find(package_code: str, branch_code: str = "A") -> BranchPackage:
        return db.scalar(
            select(BranchPackage)
            .join(Package)
            .where(Package.code == package_code)
            .where(BranchPackage.branch_id == branches[branch_code].id)
        )

    return find


@pytest.fixture
def at(monkeypatch):
    """Atur jam aplikasi, dalam WIB: at("2026-12-01 10:00")."""

    def travel(text: str) -> datetime:
        moment = datetime.fromisoformat(text).replace(tzinfo=clock.WIB)
        monkeypatch.setattr(clock, "now", lambda: moment)
        return moment

    return travel


@pytest.fixture
def buy(item):
    """Checkout lalu "I've paid", lewat API seperti yang dilakukan member."""

    def run(client: TestClient, package: str, branch: str = "A", private: dict | None = None):
        body = {"branch_package_id": item(package, branch).id, "method": "qris"}
        opened = client.post("/api/checkouts", json=body | {"private": private})
        assert opened.status_code == 201, opened.text
        paid = client.post(f"/api/payments/{opened.json()['id']}/check")
        assert paid.json()["status"] == "paid", paid.text
        return paid.json()

    return run


@pytest.fixture
def pick(db):
    """Pilihan sesi private: pick("Adi", "Muay Thai", "2026-12-07 10:30")."""

    def make(coach: str, discipline: str, when: str) -> dict:
        moment = datetime.fromisoformat(when).replace(tzinfo=clock.WIB)
        return {
            "coach_id": db.scalar(select(Coach.id).where(Coach.name == coach)),
            "discipline_id": db.scalar(select(Discipline.id).where(Discipline.name == discipline)),
            "starts_at": moment.isoformat(),
        }

    return make


@pytest.fixture
def owner(make_user, login) -> TestClient:
    return login(make_user("Owner", role="owner"))


@pytest.fixture
def raka(make_user) -> User:
    return make_user("Raka Pratama")


@pytest.fixture
def member(raka, login) -> TestClient:
    return login(raka)


@pytest.fixture
def scan(member, owner, branches):
    """Admin men-scan QR yang sedang tampil di HP member."""

    def run(branch: str = "A", client: TestClient | None = None, **extra) -> dict:
        code = (client or member).get("/api/me/qr").json()["code"]
        body = {"branch_id": branches[branch].id, "code": code} | extra
        response = owner.post("/api/admin/checkins", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    return run
