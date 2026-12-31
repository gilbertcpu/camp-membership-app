"""Checkout, riwayat pembayaran, dan sesi private milik member."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, payments, private
from app.deps import CurrentUser, Db
from app.memberships import lock_user
from app.models import (
    BranchDiscipline,
    BranchPackage,
    CoachDiscipline,
    Discipline,
    Payment,
    PrivateSession,
    User,
)
from app.presenters import payment_out, private_out
from app.schemas import (
    CheckoutIn,
    MoveIn,
    MoveOut,
    PaymentOut,
    PrivateOut,
    PrivatePickIn,
    SlotDayOut,
)

router = APIRouter(tags=["pembayaran"])
SLOT_TAKEN = "That time was just taken. Pick another one."
TOO_LATE = "It’s too late to change or cancel. Both close 1 hour before the session."


def check_private_pick(db: Session, item: BranchPackage, pick: PrivatePickIn) -> None:
    fits = db.scalar(
        select(Discipline.id)
        .join(BranchDiscipline, BranchDiscipline.discipline_id == Discipline.id)
        .join(CoachDiscipline, CoachDiscipline.discipline_id == Discipline.id)
        .where(
            Discipline.id == pick.discipline_id,
            Discipline.price_group == item.package.price_group,
            BranchDiscipline.branch_id == item.branch_id,
            CoachDiscipline.coach_id == pick.coach_id,
        )
    )
    if fits is None:
        raise HTTPException(422, "This coach doesn’t teach that at this branch.")


@router.post("/checkouts", response_model=PaymentOut, status_code=201)
def create_checkout(data: CheckoutIn, user: CurrentUser, db: Db) -> PaymentOut:
    item = db.get(BranchPackage, data.branch_package_id)
    if item is None or not item.is_active:
        raise HTTPException(404, "This package isn’t available.")
    if (item.package.category == "private") != (data.private is not None):
        raise HTTPException(422, "Pick a coach and time for private training.")
    if data.private is not None:
        check_private_pick(db, item, data.private)
    now = clock.now()
    try:
        payment = payments.open_checkout(
            db, user_id=user.id, item=item, method=data.method, now=now, pick=data.private
        )
    except payments.PaymentsOffError as exc:
        raise HTTPException(503, "Payments aren’t open yet.") from exc
    except private.SlotTakenError as exc:
        raise HTTPException(409, SLOT_TAKEN) from exc
    db.commit()
    return payment_out(db, payment, now)


def own_payment(db: Session, user: User, payment_id: int) -> Payment:
    payment = db.scalar(select(Payment).where(Payment.id == payment_id, Payment.user_id == user.id))
    if payment is None:
        raise HTTPException(404, "Payment not found.")
    return payment


@router.get("/payments", response_model=list[PaymentOut])
def my_payments(user: CurrentUser, db: Db) -> list[PaymentOut]:
    now = clock.now()
    if payments.close_expired(db, now):
        db.commit()
    rows = db.scalars(
        select(Payment)
        .where(Payment.user_id == user.id)
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .limit(200)
    )
    return [payment_out(db, p, now) for p in rows]


@router.get("/payments/{payment_id}", response_model=PaymentOut)
def get_payment(payment_id: int, user: CurrentUser, db: Db) -> PaymentOut:
    now = clock.now()
    if payments.close_expired(db, now):
        db.commit()
    return payment_out(db, own_payment(db, user, payment_id), now)


@router.post("/payments/{payment_id}/check", response_model=PaymentOut)
def check_payment(payment_id: int, user: CurrentUser, db: Db) -> PaymentOut:
    now = clock.now()
    payments.close_expired(db, now)
    payment = own_payment(db, user, payment_id)
    try:
        payments.ask_provider(db, payment, now)
    except payments.PaymentsOffError as exc:
        raise HTTPException(503, "Payments aren’t open right now.") from exc
    db.commit()
    db.refresh(payment)
    return payment_out(db, payment, now)


@router.post("/payments/{payment_id}/cancel", response_model=PaymentOut)
def cancel_payment(payment_id: int, user: CurrentUser, db: Db) -> PaymentOut:
    own_payment(db, user, payment_id)
    now = clock.now()
    lock_user(db, user.id)
    payment = db.scalar(
        select(Payment)
        .where(Payment.id == payment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if payment.status == "pending":
        payments.cancel(db, payment, now)
        db.commit()
    return payment_out(db, payment, now)


# ── Kabar dari penyedia pembayaran ──


class ProviderEvent(BaseModel):
    event_id: str
    ref: str
    status: str
    amount: int | None = None
    paid_at: AwareDatetime | None = None  # jam member membayar, menurut penyedia


async def raw_body(request: Request) -> bytes:
    return await request.body()


@router.post("/webhooks/payments", status_code=204)
def payment_webhook(
    db: Db, body: Annotated[bytes, Depends(raw_body)], x_signature: str = Header("")
) -> None:
    if not payments.valid_signature(body, x_signature):
        raise HTTPException(401, "Bad signature.")
    try:
        event = ProviderEvent.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(422, "Unknown event.") from exc
    payments.record_event(
        db,
        event_id=event.event_id,
        provider_ref=event.ref,
        kind=event.status,
        amount=event.amount,
        payload=json.loads(body),
        now=clock.now(),
        paid_at=event.paid_at,
    )
    db.commit()


# ── Sesi private ──


def own_session(db: Session, user: User, session_id: int, *, lock: bool = False) -> PrivateSession:
    if lock:
        lock_user(db, user.id)
    query = select(PrivateSession).where(
        PrivateSession.id == session_id,
        PrivateSession.user_id == user.id,
        PrivateSession.status.in_(("booked", "needs_new_time", "cancelled")),
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    session = db.scalar(query)
    if session is None:
        raise HTTPException(404, "Session not found.")
    if lock and session.status == "cancelled":
        raise HTTPException(409, "This session is already cancelled.")
    return session


@router.get("/private/{session_id}", response_model=PrivateOut)
def get_private(session_id: int, user: CurrentUser, db: Db) -> PrivateOut:
    return private_out(own_session(db, user, session_id), clock.now())


@router.get("/private/{session_id}/slots", response_model=list[SlotDayOut])
def private_slots(session_id: int, user: CurrentUser, db: Db) -> list[SlotDayOut]:
    session, now = own_session(db, user, session_id), clock.now()
    return private.open_days(db, session.coach_id, session.branch_id, now, ignore=session.id)


@router.post("/private/{session_id}/move", response_model=MoveOut)
def move_private(session_id: int, data: MoveIn, user: CurrentUser, db: Db) -> MoveOut:
    session, now = own_session(db, user, session_id, lock=True), clock.now()
    try:
        before = private.move(db, session, data.starts_at, now)
    except private.TooLateError as exc:
        raise HTTPException(409, TOO_LATE) from exc
    except private.SlotTakenError as exc:
        raise HTTPException(409, SLOT_TAKEN) from exc
    db.commit()
    db.refresh(session)
    return MoveOut(session=private_out(session, now), before=before)


@router.post("/private/{session_id}/cancel", response_model=PrivateOut)
def cancel_private(session_id: int, user: CurrentUser, db: Db) -> PrivateOut:
    session, now = own_session(db, user, session_id, lock=True), clock.now()
    if session.status == "needs_new_time":
        raise HTTPException(409, "Pick a new time with the same coach instead.")
    try:
        private.cancel(session, now)
    except private.TooLateError as exc:
        raise HTTPException(409, TOO_LATE) from exc
    db.commit()
    return private_out(session, now)
