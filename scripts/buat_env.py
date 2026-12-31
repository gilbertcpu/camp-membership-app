"""Buat file .env, atau lengkapi .env lama setelah aplikasi diperbarui.

Jalankan: python3 scripts/buat_env.py
Isi .env yang sudah ada tidak pernah diubah. Yang belum ada saja yang ditambahkan.
"""

import re
import secrets
from pathlib import Path

target = Path(__file__).resolve().parent.parent / ".env"
old = target.read_text(encoding="utf-8") if target.exists() else ""
existing = dict(re.findall(r"^[ \t]*([A-Z_]+)[ \t]*=[ \t]*(.*)$", old, re.MULTILINE))

port = existing.get("WEB_PORT", "").strip("\"' \r") or "8080"
values = {
    "PUBLIC_URL": f"http://localhost:{port}",
    # Pembayaran pura-pura, untuk mencoba. Lihat README sebelum dipakai member sungguhan.
    "PAYMENT_PROVIDER": "simulasi",
    "PAYMENT_WEBHOOK_SECRET": secrets.token_hex(32),
}
if not old:
    email = input("Email untuk akun owner [owner@camp.local]: ").strip() or "owner@camp.local"
    values = {
        "POSTGRES_PASSWORD": secrets.token_hex(24),
        "SECRET_KEY": secrets.token_hex(32),
        "ADMIN_EMAIL": email,
        "ADMIN_PASSWORD": secrets.token_urlsafe(12),
        "COOKIE_SECURE": "false",
        "WEB_PORT": port,
        **values,
    }

missing = {key: value for key, value in values.items() if key not in existing}
if missing:
    gap = "\n" if old and not old.endswith("\n") else ""
    with target.open("a", encoding="utf-8") as file:
        file.write(gap + "".join(f"{key}={value}\n" for key, value in missing.items()))

if not old:
    print(f"\n.env dibuat.\n  Email owner   : {values['ADMIN_EMAIL']}")
    print(f"  Password owner: {values['ADMIN_PASSWORD']}")
elif missing:
    print("Ditambahkan ke .env: " + ", ".join(missing) + ". Isi yang lama tidak berubah.")
else:
    print(".env sudah lengkap, jadi tidak diubah.")
print("\nLanjutkan dengan: docker compose up --build -d")
