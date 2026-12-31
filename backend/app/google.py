"""Masuk dengan Google (OpenID Connect, alur authorization code)."""

import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
STATE_COOKIE = "camp_google_state"
PENDING_COOKIE = "camp_google_pending"
PENDING_MINUTES = 15


class GoogleError(Exception):
    pass


def redirect_uri() -> str:
    return get_settings().public_url.rstrip("/") + "/api/auth/google/callback"


def start() -> tuple[str, str]:
    """Alamat halaman Google, dan nilai `state` untuk disimpan di cookie."""
    state = secrets.token_urlsafe(24)
    query = urllib.parse.urlencode(
        {
            "client_id": get_settings().google_client_id,
            "redirect_uri": redirect_uri(),
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": state,
            "prompt": "select_account",
        }
    )
    return f"{AUTH_URL}?{query}", state


def exchange_code(code: str) -> str:
    """Tukar kode dengan ID token, langsung ke server Google."""
    settings = get_settings()
    body = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": redirect_uri(),
            "grant_type": "authorization_code",
        }
    ).encode()
    try:
        with urllib.request.urlopen(TOKEN_URL, body, timeout=10) as response:
            return json.load(response)["id_token"]
    except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
        raise GoogleError("Google tidak memberikan ID token") from exc


def read_id_token(token: str, nonce: str) -> dict[str, str]:
    """Isi ID token. Tanda tangannya tidak perlu diperiksa karena token ini diterima langsung
    dari server Google lewat HTTPS, bukan dari browser (OpenID Connect Core 3.1.3.7)."""
    try:
        claims = jwt.decode(
            token,
            audience=get_settings().google_client_id,
            options={
                "verify_signature": False,
                "verify_aud": True,
                "verify_exp": True,
                "require": ["sub", "aud", "iss", "exp"],
            },
        )
    except jwt.InvalidTokenError as exc:
        raise GoogleError("ID token tidak valid") from exc
    if claims["iss"] not in ISSUERS or claims.get("nonce") != nonce:
        raise GoogleError("ID token bukan untuk permintaan ini")
    if not claims.get("email") or claims.get("email_verified") is not True:
        raise GoogleError("Email Google belum terverifikasi")
    email = claims["email"].strip().lower()
    return {
        "sub": str(claims["sub"]),
        "email": email,
        "name": (claims.get("name") or email.split("@")[0])[:100],
    }


def pack_pending(person: dict[str, str]) -> str:
    """Simpan data Google sementara, sampai member mengisi nomor HP."""
    expires = datetime.now(UTC) + timedelta(minutes=PENDING_MINUTES)
    claims = {"google": person, "exp": expires, "aud": "google-pending"}
    return jwt.encode(claims, get_settings().secret_key, "HS256")


def unpack_pending(token: str) -> dict[str, str] | None:
    try:
        claims = jwt.decode(
            token, get_settings().secret_key, algorithms=["HS256"], audience="google-pending"
        )
        return claims["google"]
    except (jwt.InvalidTokenError, KeyError):
        return None
