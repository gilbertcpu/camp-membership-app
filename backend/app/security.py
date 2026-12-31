import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings
from app.models import User

COOKIE_NAME = "camp_session"
QR_SECONDS = 30
_hasher = PasswordHasher()
# Dipakai saat email tidak terdaftar, supaya waktu respons login tidak membocorkan email mana
# yang punya akun.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return password_hash is not None


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ── QR yang berganti ──


def new_qr_secret() -> str:
    return secrets.token_urlsafe(32)


def _qr_signature(user: User, window: int) -> str:
    digest = hmac.digest(user.qr_secret.encode(), f"{user.id}.{window}".encode(), "sha256")
    return base64.urlsafe_b64encode(digest[:15]).decode()


def qr_code(user: User, now: datetime) -> str:
    window = int(now.timestamp()) // QR_SECONDS
    return f"{user.id}.{window}.{_qr_signature(user, window)}"


def qr_user_id(code: str) -> int | None:
    head = code.split(".")[0]
    return int(head) if head.isascii() and head.isdigit() and len(head) < 10 else None


def qr_is_current(user: User, code: str, now: datetime) -> bool | None:
    """True: berlaku. False: asli tapi sudah lama (mungkin screenshot). None: bukan QR camp."""
    try:
        _, window_text, signature = code.split(".")
        window = int(window_text)
    except ValueError:
        return None
    if not hmac.compare_digest(signature.encode(), _qr_signature(user, window).encode()):
        return None
    # Kode sebelumnya masih diterima, karena bisa berganti tepat saat di-scan.
    return 0 <= int(now.timestamp()) // QR_SECONDS - window <= 1


# ── Sesi login ──


def _login_fingerprint(user: User) -> str:
    """Berubah saat password diganti, jadi semua perangkat lain otomatis keluar."""
    return hash_token(f"{user.password_hash}|{user.google_sub}")[:16]


def create_session_token(user: User) -> str:
    settings = get_settings()
    expires = datetime.now(UTC) + timedelta(hours=settings.session_hours)
    claims = {"sub": str(user.id), "exp": expires, "fp": _login_fingerprint(user)}
    return jwt.encode(claims, settings.secret_key, "HS256")


def read_session_token(token: str) -> tuple[int, str] | None:
    try:
        payload = jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "fp"]},
        )
        return int(payload["sub"]), str(payload["fp"])
    except (jwt.InvalidTokenError, ValueError):
        return None


def session_matches(user: User, fingerprint: str) -> bool:
    return user.deleted_at is None and hmac.compare_digest(fingerprint, _login_fingerprint(user))
