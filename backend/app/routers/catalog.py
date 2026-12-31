from collections.abc import Sequence

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from app import clock, payments, private
from app.config import get_settings
from app.deps import Db
from app.models import (
    Branch,
    BranchDiscipline,
    BranchPackage,
    Coach,
    CoachAvailability,
    Discipline,
    GymClass,
    Package,
)
from app.schemas import (
    BranchInfoOut,
    BranchPackageOut,
    ClassOut,
    CoachOut,
    CoachPickOut,
    ConfigOut,
    PrivateDisciplineOut,
    PrivatePriceOut,
    SlotDayOut,
)

router = APIRouter(tags=["katalog"])


@router.get("/config", response_model=ConfigOut)
def config() -> ConfigOut:
    settings = get_settings()
    return ConfigOut(
        google=bool(settings.google_client_id and settings.google_client_secret),
        payments=settings.payment_provider,
    )


@router.get("/branches", response_model=list[BranchInfoOut])
def branches(db: Db) -> Sequence[Branch]:
    return db.scalars(select(Branch).options(selectinload(Branch.hours)).order_by(Branch.id)).all()


@router.get("/branches/{branch_id}/packages", response_model=list[BranchPackageOut])
def packages(branch_id: int, db: Db) -> Sequence[BranchPackage]:
    return db.scalars(
        select(BranchPackage)
        .join(BranchPackage.package)
        .options(joinedload(BranchPackage.package))
        .where(BranchPackage.branch_id == branch_id, BranchPackage.is_active)
        .order_by(Package.sort_order)
    ).all()


@router.get("/branches/{branch_id}/classes", response_model=list[ClassOut])
def classes(branch_id: int, db: Db) -> Sequence[GymClass]:
    return db.scalars(
        select(GymClass)
        .where(GymClass.branch_id == branch_id)
        .order_by(GymClass.weekday, GymClass.start_time, GymClass.id)
    ).all()


@router.get("/coaches", response_model=list[CoachOut])
def coaches(db: Db) -> list[CoachOut]:
    cheapest = dict(
        db.execute(
            select(Package.price_group, func.min(BranchPackage.price))
            .join(BranchPackage)
            .where(Package.category == "private", BranchPackage.is_active)
            .group_by(Package.price_group)
        ).all()
    )
    rows = db.scalars(
        select(Coach)
        .options(selectinload(Coach.disciplines), selectinload(Coach.availability))
        .where(Coach.is_active)
        .order_by(Coach.id)
    )
    return [
        CoachOut(
            id=coach.id,
            name=coach.name,
            photo_url=coach.photo_url,
            bio=coach.bio,
            record=coach.record,
            disciplines=[d.name for d in coach.disciplines],
            branch_ids=sorted({a.branch_id for a in coach.availability}),
            price_from=min(
                (cheapest[d.price_group] for d in coach.disciplines if d.price_group in cheapest),
                default=None,
            ),
        )
        for coach in rows
    ]


@router.get("/branches/{branch_id}/private", response_model=list[PrivateDisciplineOut])
def private_options(branch_id: int, db: Db) -> list[PrivateDisciplineOut]:
    """Pilihan di layar Private training: disiplin, coach yang mengajar di sini, dan harganya."""
    prices: dict[str, list[PrivatePriceOut]] = {}
    for item in db.scalars(
        select(BranchPackage)
        .join(BranchPackage.package)
        .options(joinedload(BranchPackage.package))
        .where(
            BranchPackage.branch_id == branch_id,
            BranchPackage.is_active,
            Package.category == "private",
        )
        .order_by(Package.group_size)
    ):
        prices.setdefault(item.package.price_group, []).append(
            PrivatePriceOut(
                people=item.package.group_size, branch_package_id=item.id, price=item.price
            )
        )
    available = select(CoachAvailability.coach_id).where(CoachAvailability.branch_id == branch_id)
    here = db.scalars(
        select(Coach)
        .options(selectinload(Coach.disciplines))
        .where(Coach.is_active, Coach.id.in_(available))
        .order_by(Coach.id)
    ).all()
    disciplines = db.scalars(
        select(Discipline)
        .join(BranchDiscipline)
        .where(BranchDiscipline.branch_id == branch_id)
        .order_by(Discipline.id)
    )
    options = [
        PrivateDisciplineOut(
            id=d.id,
            name=d.name,
            coaches=[CoachPickOut.model_validate(c) for c in here if d in c.disciplines],
            prices=prices.get(d.price_group, []),
        )
        for d in disciplines
    ]
    return [option for option in options if option.coaches and option.prices]


@router.get("/branches/{branch_id}/coaches/{coach_id}/slots", response_model=list[SlotDayOut])
def slots(branch_id: int, coach_id: int, db: Db) -> list[SlotDayOut]:
    now = clock.now()
    if payments.close_expired(db, now):
        db.commit()  # jam dari checkout yang tidak dibayar terbuka lagi
    return private.open_days(db, coach_id, branch_id, now)
