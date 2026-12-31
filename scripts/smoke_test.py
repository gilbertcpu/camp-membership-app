"""Uji asap: coba alur utama lewat HTTP pada aplikasi yang sedang berjalan.

Dipakai oleh GitHub Actions. Skrip ini MEMBUAT member, pembayaran, dan check-in palsu, jadi hanya
mau jalan kalau variabel CI diisi. Jangan dijalankan pada data yang dipakai sungguhan.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")
REPLICAS = int(os.environ.get("REPLICAS", "2"))


class Client:
    def __init__(self) -> None:
        jar = urllib.request.HTTPCookieProcessor(CookieJar())
        self.opener = urllib.request.build_opener(jar)

    def call(self, method: str, path: str, body: dict | None = None):
        request = urllib.request.Request(
            BASE_URL + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with self.opener.open(request, timeout=10) as response:
            return json.loads(response.read() or b"null"), response.headers


def check(name: str, ok: bool, detail: object = "") -> None:
    print(f"{'OK   ' if ok else 'GAGAL'} {name} {detail if not ok else ''}".rstrip())
    if not ok:
        sys.exit(1)


def wait_until_ready(seconds: int = 60) -> None:
    deadline = time.monotonic() + seconds
    while True:
        try:
            body, _ = Client().call("GET", "/api/ready")
            return check("API siap", body == {"status": "ready"}, body)
        except (urllib.error.URLError, OSError, ValueError) as error:
            if time.monotonic() > deadline:
                check("API siap", False, error)
            time.sleep(2)


def main() -> None:
    if not os.environ.get("CI"):
        sys.exit("Skrip ini membuat data palsu. Isi CI=1 kalau memang itu yang kamu mau.")
    wait_until_ready()

    page = urllib.request.urlopen(BASE_URL + "/packages", timeout=10)
    check("halaman web terbuka", b'<div id="root">' in page.read())
    check("header keamanan terpasang", "Content-Security-Policy" in page.headers)

    member, owner = Client(), Client()
    # Replika yang baru siap butuh beberapa detik sampai ikut mendapat permintaan.
    hosts: set[str] = set()
    deadline = time.monotonic() + 30
    while len(hosts) < REPLICAS and time.monotonic() < deadline:
        hosts.add(member.call("GET", "/api/health")[1]["X-Served-By"])
        time.sleep(0.1)
    check(f"{REPLICAS} replika menjawab", len(hosts) == REPLICAS, hosts)

    branches, _ = member.call("GET", "/api/branches")
    for branch in branches:
        classes, _ = member.call("GET", f"/api/branches/{branch['id']}/classes")
        check(f"jadwal {branch['name']} terisi", len(classes) > 0)
    branch = branches[0]
    items, _ = member.call("GET", f"/api/branches/{branch['id']}/packages")
    item = next(i for i in items if i["package"]["code"] == "regular-black")

    account = {
        "name": "Uji Asap",
        "email": f"uji-{time.time_ns()}@example.com",
        "phone": "081234567890",
        "password": os.urandom(12).hex(),
    }
    member.call("POST", "/api/auth/register", account)
    order = {"branch_package_id": item["id"], "method": "qris"}
    payment, _ = member.call("POST", "/api/checkouts", order)
    check("checkout dibuat", payment["status"] == "pending", payment)
    paid, _ = member.call("POST", f"/api/payments/{payment['id']}/check")
    check("pembayaran simulasi lunas", paid["status"] == "paid", paid)

    login = {"email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"]}
    owner.call("POST", "/api/auth/login", login)
    code = member.call("GET", "/api/me/qr")[0]["code"]
    scan = {"branch_id": branch["id"], "code": code}
    result, _ = owner.call("POST", "/api/admin/checkins", scan)
    check("check-in diterima", result["result"] == "ok", result)
    again, _ = owner.call("POST", "/api/admin/checkins", scan)
    check("scan ganda tidak memotong sesi", again["result"] == "already_in", again)

    profile, _ = member.call("GET", "/api/me/profile")
    check("sisa sesi berkurang 1", profile["memberships"][0]["sessions_left"] == 7, profile)
    member.call("DELETE", "/api/me")
    check("akun uji dihapus", True)


if __name__ == "__main__":
    main()
