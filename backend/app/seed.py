"""Isi data awal: cabang, jam buka, paket, harga, jadwal, coach, dan akun owner.

Aman dijalankan berulang kali. Data yang sudah ada (termasuk harga yang diubah admin) tidak
ditimpa.
"""

from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.models import (
    Branch,
    BranchDiscipline,
    BranchHours,
    BranchPackage,
    Coach,
    CoachAvailability,
    CoachDiscipline,
    Discipline,
    GymClass,
    Package,
    User,
)
from app.security import hash_password, new_qr_secret

# Alamat dan nomor WhatsApp masih contoh. Ganti lewat database atau di sini sebelum dipakai.
BRANCHES = [
    ("A", "Branch A", "Jl. Contoh No. 12, Kota Contoh 10000", "0812 0000 0001"),
    ("B", "Branch B", "Jl. Contoh No. 34, Kota Contoh 20000", "0812 0000 0002"),
]

# kode, kategori, nama, sesi per periode, satuan, jumlah periode, orang, harga A, harga B
PACKAGES = [
    ("regular-gray", "regular", "Regular Gray", 4, "30_hari", 1, 1, 425_000, 450_000),
    ("regular-black", "regular", "Regular Black", 8, "30_hari", 1, 1, 650_000, 700_000),
    ("regular-gold", "regular", "Regular Gold", 12, "30_hari", 1, 1, 775_000, 800_000),
    ("kids-gray", "kids", "Kids Gray", 4, "30_hari", 1, 1, 425_000, 450_000),
    ("kids-black", "kids", "Kids Black", 8, "30_hari", 1, 1, 650_000, 700_000),
    ("visit", "visit", "Visit", 1, "30_hari", 1, 1, 160_000, 180_000),
    (
        "unlimited-1-bulan",
        "unlimited",
        "Unlimited 1 month",
        26,
        "bulan",
        1,
        1,
        1_100_000,
        1_100_000,
    ),
    (
        "unlimited-1-tahun",
        "unlimited",
        "Unlimited 1 year",
        26,
        "bulan",
        12,
        1,
        7_000_000,
        7_000_000,
    ),
]
PRIVATE = [
    ("striking", "Private Boxing / Muay Thai", (300_000, 450_000, 600_000, 750_000)),
    ("mma", "Private MMA", (325_000, 500_000, 625_000, 775_000)),
]
for _code, _name, _prices in PRIVATE:
    for _people, _price in enumerate(_prices, start=1):
        PACKAGES.append(
            (f"private-{_code}-{_people}", "private",
             f"{_name}, {_people} {'person' if _people == 1 else 'people'}",
             1, "sesi", 1, _people, _price, _price)
        )  # fmt: skip

# Jadwal dari poster "Class Schedule" camp, berlaku sama di kedua cabang. 1 = Senin ... 6 = Sabtu.
# Sparring termasuk kelas Regular, jadi memotong 1 sesi.
WEEKDAYS, SATURDAY = (1, 2, 3, 4, 5), (6,)
STRIKING = "Boxing / Muay Thai"
SCHEDULE = [
    (WEEKDAYS + SATURDAY, "08:30", "10:00", STRIKING, "regular", None),
    (WEEKDAYS + SATURDAY, "10:00", "11:30", STRIKING, "regular", None),
    (SATURDAY, "10:00", "11:00", STRIKING, "kids", "ages 5–12"),
    (SATURDAY, "13:00", "14:30", STRIKING, "regular", None),
    (WEEKDAYS + SATURDAY, "14:30", "16:00", STRIKING, "regular", None),
    (WEEKDAYS, "16:00", "17:30", STRIKING, "regular", None),
    ((3,), "16:00", "17:00", STRIKING, "kids", "ages 5–12"),
    (WEEKDAYS, "17:30", "19:00", STRIKING, "regular", None),
    (WEEKDAYS, "19:00", "20:30", STRIKING, "regular", None),
    ((2, 4), "19:00", "20:30", "Sparring", "regular", "floor 3"),
    ((5,), "19:00", "20:30", "Sparring MMA", "regular", "floor 3"),
]
CLASSES = {"A": SCHEDULE, "B": SCHEDULE}

# Jam buka. Jam private mengikuti jam ini.
HOURS = [
    (WEEKDAYS, "08:30", "13:00"),
    (WEEKDAYS, "14:30", "20:30"),
    (SATURDAY, "08:30", "16:00"),
]

DISCIPLINES = [
    ("Boxing", "striking", "AB"),
    ("Muay Thai", "striking", "AB"),
    ("MMA", "mma", "AB"),
    ("Grappling", "mma", "B"),
]
# Hari per cabang masih contoh: coach yang mengajar di dua cabang dibagi per hari, karena satu
# orang tidak bisa berada di dua tempat. Jamnya sepanjang jam buka.
COACHES = [
    ("Adi", ("Boxing", "Muay Thai"), {"A": (1, 2, 3, 4, 5, 6)}),
    ("Dewi", ("Boxing", "Muay Thai"), {"A": (1, 3, 5), "B": (2, 4, 6)}),
    ("Bima", ("Boxing", "Muay Thai", "MMA", "Grappling"), {"A": (2, 4, 6), "B": (1, 3, 5)}),
    ("Reza", ("MMA", "Grappling"), {"A": (1, 3, 5), "B": (2, 4, 6)}),
    ("Fajar", ("Boxing", "Muay Thai"), {"B": (1, 2, 3, 4, 5, 6)}),
]


def seed_catalog(db: Session) -> None:
    branches: dict[str, Branch] = {}
    for code, name, address, whatsapp in BRANCHES:
        branch = db.scalar(select(Branch).where(Branch.code == code))
        if branch is None:
            branch = Branch(code=code, name=name)
            db.add(branch)
        branch.address = branch.address or address
        branch.whatsapp = branch.whatsapp or whatsapp
        db.flush()
        branches[code] = branch

    for order, (code, category, name, sessions, unit, count, people, *prices) in enumerate(
        PACKAGES
    ):
        package = db.scalar(select(Package).where(Package.code == code))
        if package is not None:
            continue
        package = Package(
            code=code,
            category=category,
            name=name,
            sessions_per_period=sessions,
            period_unit=unit,
            period_count=count,
            group_size=people,
            price_group=code.split("-")[1] if category == "private" else None,
            sort_order=order,
        )
        db.add(package)
        db.flush()
        for (branch_code, *_), price in zip(BRANCHES, prices, strict=True):
            db.add(
                BranchPackage(
                    branch_id=branches[branch_code].id, package_id=package.id, price=price
                )
            )

    for branch_code, rows in CLASSES.items():
        branch_id = branches[branch_code].id
        if db.scalar(select(GymClass.id).where(GymClass.branch_id == branch_id).limit(1)):
            continue
        for weekdays, start, end, discipline, category, note in rows:
            for weekday in weekdays:
                db.add(
                    GymClass(
                        branch_id=branch_id,
                        category=category,
                        discipline=discipline,
                        weekday=weekday,
                        start_time=time.fromisoformat(start),
                        end_time=time.fromisoformat(end),
                        note=note,
                    )
                )

    seed_private(db, branches)


def seed_private(db: Session, branches: dict[str, Branch]) -> None:
    """Jam buka, disiplin, dan coach. Masing-masing hanya diisi kalau tabelnya masih kosong."""
    for branch in branches.values():
        if db.scalar(select(BranchHours.id).where(BranchHours.branch_id == branch.id).limit(1)):
            continue
        for weekdays, opens, closes in HOURS:
            for weekday in weekdays:
                db.add(
                    BranchHours(
                        branch_id=branch.id,
                        weekday=weekday,
                        opens_at=time.fromisoformat(opens),
                        closes_at=time.fromisoformat(closes),
                    )
                )
    db.flush()  # jam buka harus ada lebih dulu; database memeriksa jam coach terhadapnya

    if db.scalar(select(Discipline.id).limit(1)) is None:
        for name, price_group, codes in DISCIPLINES:
            discipline = Discipline(name=name, price_group=price_group)
            db.add(discipline)
            db.flush()
            for code in codes:
                db.add(BranchDiscipline(branch_id=branches[code].id, discipline_id=discipline.id))
        db.flush()

    if db.scalar(select(Coach.id).limit(1)) is None:
        ids = dict(db.execute(select(Discipline.name, Discipline.id)).all())
        for name, teaches, places in COACHES:
            coach = Coach(name=name)
            db.add(coach)
            db.flush()
            for discipline_name in teaches:
                db.add(CoachDiscipline(coach_id=coach.id, discipline_id=ids[discipline_name]))
            for code, days in places.items():
                for weekdays, opens, closes in HOURS:
                    for weekday in set(weekdays) & set(days):
                        db.add(
                            CoachAvailability(
                                coach_id=coach.id,
                                branch_id=branches[code].id,
                                weekday=weekday,
                                start_time=time.fromisoformat(opens),
                                end_time=time.fromisoformat(closes),
                            )
                        )


def seed_owner(db: Session) -> None:
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password:
        print("ADMIN_EMAIL / ADMIN_PASSWORD kosong: akun owner tidak dibuat.")
        return
    email = settings.admin_email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        return
    db.add(
        User(
            name="Owner",
            email=email,
            password_hash=hash_password(settings.admin_password),
            role="owner",
            qr_secret=new_qr_secret(),
        )
    )
    print(f"Akun owner dibuat: {email}")


def main() -> None:
    with Session(get_engine()) as db:
        seed_catalog(db)
        seed_owner(db)
        db.commit()
    print("Data awal siap.")


if __name__ == "__main__":
    main()
