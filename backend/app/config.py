from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str
    secret_key: str = Field(min_length=32)
    cookie_secure: bool = False
    session_hours: int = 24 * 7
    # Scan kedua dalam jeda ini harus dikonfirmasi admin, supaya QR yang ter-scan dua kali
    # tidak memotong dua sesi.
    checkin_gap_minutes: int = 30
    # Alamat aplikasi, untuk tautan di email dan alamat balik Google.
    public_url: str = "http://localhost:8080"
    # Versi yang sedang berjalan, diisi oleh Helm chart. Terlihat di /api/health.
    app_version: str = "dev"

    # "simulasi" menganggap setiap tagihan lunas begitu member menekan "I've paid". Hanya untuk
    # mencoba aplikasi. "off" menolak checkout.
    payment_provider: Literal["off", "simulasi"] = "off"
    payment_webhook_secret: str | None = Field(default=None, min_length=32)

    # Kosong: tombol Google tidak ditampilkan.
    google_client_id: str | None = None
    google_client_secret: str | None = None

    # Kosong: isi email hanya ditulis ke log API.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    mail_from: str = "Camp <no-reply@localhost>"

    # Hanya dipakai oleh app.seed untuk membuat akun owner pertama.
    admin_email: str | None = None
    admin_password: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
