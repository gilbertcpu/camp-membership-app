"""Aturan paket dan check-in."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from sqlalchemy import func, select

from app.models import Checkin, Membership


def packages(client) -> list[dict]:
    return client.get("/api/me/profile").json()["memberships"]


def span(package: dict) -> tuple[date, date]:
    return date.fromisoformat(package["starts_on"]), date.fromisoformat(package["ends_on"])


def test_paket_berlaku_sampai_akhir_hari_terakhir(at, buy, scan, member):
    at("2026-12-01 23:30")
    buy(member, "regular-black")
    assert span(packages(member)[0]) == (date(2026, 12, 1), date(2026, 12, 30))
    at("2026-12-30 20:00")
    assert scan()["result"] == "ok"
    at("2026-12-31 08:30")
    assert scan()["result"] == "ended"


def test_1_check_in_1_sesi_dan_boleh_beberapa_kali_sehari(at, buy, scan, member):
    at("2026-12-01 08:30")
    buy(member, "regular-black")
    assert scan()["membership"]["sessions_left"] == 7
    at("2026-12-01 10:00")
    assert scan()["membership"]["sessions_left"] == 6
    assert member.get("/api/me/profile").json()["total_checkins"] == 2


def test_scan_ganda_harus_dikonfirmasi(at, buy, scan, member):
    at("2026-12-01 17:28")
    buy(member, "regular-black")
    assert scan()["result"] == "ok"
    at("2026-12-01 17:29")
    again = scan()
    assert (again["result"], again["can_repeat"]) == ("already_in", True)
    assert again["membership"]["sessions_left"] == 7
    assert scan(again=True)["membership"]["sessions_left"] == 6


def test_scan_ganda_setelah_sesi_terakhir_bukan_penolakan(at, buy, scan, member):
    at("2026-12-01 10:00")
    buy(member, "visit")
    assert scan()["result"] == "ok"
    at("2026-12-01 10:01")
    again = scan(again=True)
    assert (again["result"], again["can_repeat"]) == ("already_in", False)
    at("2026-12-01 14:30")
    assert scan()["result"] == "no_sessions"


def test_paket_hanya_berlaku_di_cabangnya(at, buy, scan, member):
    at("2026-12-01 10:00")
    buy(member, "regular-black", "A")
    refused = scan("B")
    assert refused["result"] == "wrong_branch"
    assert refused["membership"]["branch"]["name"] == "Branch A"
    buy(member, "regular-gray", "B")
    assert scan("B")["membership"]["sessions_left"] == 3
    assert {p["branch"]["code"]: p["sessions_left"] for p in packages(member)} == {"A": 8, "B": 3}


def test_belum_punya_paket(at, scan):
    at("2026-12-01 10:00")
    assert scan()["result"] == "no_package"


def test_perpanjangan_mulai_besoknya(at, buy, member):
    at("2026-12-01 10:00")
    buy(member, "regular-black")
    at("2026-12-24 17:05")
    buy(member, "regular-black")
    first, second = packages(member)
    assert span(second) == (date(2026, 12, 31), date(2027, 1, 29))
    assert (first["status"], second["status"]) == ("active", "upcoming")


def test_paket_berikutnya_maju_ke_hari_sesi_terakhir(at, buy, scan, member, owner):
    at("2026-12-01 10:00")
    buy(member, "regular-gray")
    buy(member, "regular-black")
    buy(member, "regular-gold")
    for day in (2, 3, 4):
        at(f"2026-12-{day:02} 10:00")
        assert scan()["moved"] is None
    at("2026-12-24 17:28")
    last = scan()
    assert last["moved"] == {
        "package_name": "Regular Black",
        "old_starts_on": "2026-12-31",
        "old_ends_on": "2027-01-29",
        "starts_on": "2026-12-24",
        "ends_on": "2027-01-22",
    }
    gray, black, gold = packages(member)
    assert (gray["status"], black["status"], gold["status"]) == ("used_up", "active", "upcoming")
    assert span(gold)[0] == date(2027, 1, 23)

    # Undo mengembalikan semuanya, termasuk antreannya.
    assert owner.post(f"/api/admin/checkins/{last['checkin_id']}/undo").status_code == 204
    gray, black, gold = packages(member)
    assert (gray["status"], gray["sessions_left"]) == ("active", 1)
    assert (span(black)[0], span(gold)[0]) == (date(2026, 12, 31), date(2027, 1, 30))


def test_undo_ditolak_kalau_paket_berikutnya_sudah_dipakai(at, buy, scan, member, owner):
    at("2026-12-01 10:00")
    buy(member, "visit")
    buy(member, "regular-gray")
    first = scan()
    at("2026-12-01 14:30")
    second = scan()
    assert second["membership"]["package"]["name"] == "Regular Gray"
    url = "/api/admin/checkins/{}/undo"
    assert owner.post(url.format(first["checkin_id"])).status_code == 409
    assert owner.post(url.format(second["checkin_id"])).status_code == 204
    assert owner.post(url.format(first["checkin_id"])).status_code == 204
    assert [p["sessions_left"] for p in packages(member)] == [1, 4]
    at("2026-12-02 10:00")
    third = scan()
    at("2026-12-03 10:00")
    assert owner.post(url.format(third["checkin_id"])).status_code == 409  # sudah lewat hari


def test_beli_setelah_sesi_habis_mulai_hari_ini(at, buy, scan, member):
    at("2026-12-01 10:00")
    buy(member, "visit")
    scan()
    at("2026-12-01 14:30")
    assert scan()["result"] == "no_sessions"
    buy(member, "regular-gray")
    assert span(packages(member)[1])[0] == date(2026, 12, 1)
    assert scan()["membership"]["sessions_left"] == 3


def test_unlimited_setahun_kuotanya_kembali_tiap_bulan(db, at, buy, scan, member, raka, branches):
    start = at("2026-12-01 10:00")
    buy(member, "unlimited-1-tahun")
    row = db.scalar(select(Membership))
    assert row.ends_on == date(2027, 11, 30)
    for _ in range(26):
        db.add(
            Checkin(
                user_id=raka.id,
                branch_id=branches["A"].id,
                membership_id=row.id,
                checked_in_at=start,
                checked_in_by_id=raka.id,
            )
        )
    db.commit()
    at("2026-12-05 10:00")
    assert scan()["result"] == "no_sessions"
    assert packages(member)[0]["status"] == "active"
    at("2027-01-01 08:30")
    assert scan()["membership"]["sessions_left"] == 25


def test_kids_dan_regular_berjalan_terpisah_dan_harus_dipilih(at, buy, scan, member):
    at("2026-12-02 10:00")
    buy(member, "regular-gray")
    buy(member, "kids-gray")
    assert [p["status"] for p in packages(member)] == ["active", "active"]
    asked = scan()
    assert asked["result"] == "choose"
    kids = next(c for c in asked["choices"] if c["package"]["category"] == "kids")
    chosen = scan(membership_id=kids["id"])
    assert (chosen["result"], chosen["membership"]["id"]) == ("ok", kids["id"])


@pytest.mark.parametrize("seconds,result", [(0, "ok"), (30, "ok"), (61, "old_code")])
def test_qr_berganti_tiap_30_detik(at, buy, member, owner, branches, seconds, result):
    at("2026-12-01 10:00:00")
    buy(member, "regular-black")
    code = member.get("/api/me/qr").json()
    assert code["seconds_left"] == 30
    at(f"2026-12-01 10:{seconds // 60:02}:{seconds % 60:02}")
    body = {"branch_id": branches["A"].id, "code": code["code"]}
    assert owner.post("/api/admin/checkins", json=body).json()["result"] == result


def test_qr_palsu_ditolak(at, member, owner, branches, raka, make_user):
    at("2026-12-01 10:00")
    other = make_user("Yoga")
    _, window, signature = member.get("/api/me/qr").json()["code"].split(".")
    for code in ("x", "1.2", f"{other.id}.{window}.{signature}", f"{raka.id}.{window}.é", "9" * 90):
        body = {"branch_id": branches["A"].id, "code": code}
        assert owner.post("/api/admin/checkins", json=body).json()["result"] == "unknown"


def test_sesi_terakhir_tidak_terpakai_dua_kali(db, at, buy, member, owner, branches):
    """Sepuluh scan bersamaan saat sisa sesi tinggal 1."""
    at("2026-12-01 10:00")
    buy(member, "visit")
    code = member.get("/api/me/qr").json()["code"]
    body = {"branch_id": branches["A"].id, "code": code, "again": True}
    with ThreadPoolExecutor(10) as pool:
        results = list(
            pool.map(
                lambda _: owner.post("/api/admin/checkins", json=body).json()["result"], range(10)
            )
        )
    assert results.count("ok") == 1
    assert db.scalar(select(func.count(Checkin.id))) == 1


def test_hp_member_ikut_menampilkan_hasil_scan(at, buy, scan, member, owner):
    at("2026-12-01 10:00")
    assert member.get("/api/me/last-scan").json() is None
    scan()
    assert member.get("/api/me/last-scan").json()["result"] == "no_package"
    buy(member, "regular-black")
    result = scan()
    shown = member.get("/api/me/last-scan").json()
    assert (shown["result"], shown["membership"]["sessions_left"]) == ("ok", 7)
    owner.post(f"/api/admin/checkins/{result['checkin_id']}/undo")
    assert member.get("/api/me/last-scan").json() is None


def test_cari_member(at, buy, member, owner, make_user, login, branches):
    at("2026-12-01 10:00")
    buy(member, "regular-black")
    buy(login(make_user("Dimas Wijaya")), "regular-gold", "B")
    make_user("Nadia Putri")
    url = f"/api/admin/branches/{branches['A'].id}/members"

    def find(q: str) -> list[tuple]:
        rows = owner.get(url, params={"q": q}).json()
        return [(r["name"], r["status"], r["problem"]) for r in rows]

    assert find("raka") == [("Raka Pratama", "8 sessions left", False)]
    assert find("dimas") == [("Dimas Wijaya", "Branch B only", True)]
    assert find("nadia") == [("Nadia Putri", "No package", True)]
    assert len(find("0812-3456")) == 3
    assert find("%") == []
    found = owner.get(url, params={"q": "raka"}).json()[0]
    body = {"branch_id": branches["A"].id, "user_id": found["id"]}
    assert owner.post("/api/admin/checkins", json=body).json()["result"] == "ok"
    assert find("") == [("Raka Pratama", "7 sessions left", False)]
