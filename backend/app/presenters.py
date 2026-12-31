from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.clock import day_of
from app.memberships import describe
from app.models import Checkin, Payment, PrivateSession, User
from app.schemas import (
    BranchOut,
    CheckinOut,
    CoachPickOut,
    PaymentOut,
    PrivateOut,
    UserOut,
)

# Ganti jam dan batal ditutup 1 jam sebelum sesi private.
CHANGE_CLOSES = timedelta(hours=1)


def user_out(user: User) -> UserOut:
    return UserOut.model_validate(
        {
            **{
                name: getattr(user, name) for name in UserOut.model_fields if name != "has_password"
            },
            "has_password": user.password_hash is not None,
        }
    )


def private_out(session: PrivateSession, now: datetime) -> PrivateOut:
    change_until = session.starts_at - CHANGE_CLOSES
    return PrivateOut(
        id=session.id,
        status=session.status,
        branch=BranchOut.model_validate(session.branch),
        coach=CoachPickOut.model_validate(session.coach),
        discipline=session.discipline.name,
        people=session.payment.branch_package.package.group_size,
        paid=session.payment.amount,
        starts_at=session.starts_at,
        ends_at=session.ends_at,
        change_until=change_until,
        can_change=session.status == "needs_new_time"
        or (session.status == "booked" and now <= change_until),
    )


def payment_out(db: Session, payment: Payment, now: datetime) -> PaymentOut:
    item = payment.branch_package
    private = payment.private_session
    name = f"Private {private.discipline.name}" if private else item.package.name
    return PaymentOut(
        id=payment.id,
        status=payment.status,
        method=payment.method,
        amount=payment.amount,
        name=name,
        category=item.package.category,
        branch=BranchOut.model_validate(item.branch),
        member_name=payment.user.name,
        pay_code=payment.pay_code if payment.status == "pending" else None,
        receipt_no=payment.receipt_no,
        created_at=payment.created_at,
        expires_at=payment.expires_at,
        seconds_left=max(0, int((payment.expires_at - now).total_seconds()))
        if payment.status == "pending"
        else 0,
        closed_at=payment.closed_at,
        membership=describe(db, payment.membership, day_of(now)) if payment.membership else None,
        private=private_out(private, now) if private else None,
    )


def checkin_out(checkin: Checkin, name: str, branch: BranchOut) -> CheckinOut:
    return CheckinOut(id=checkin.id, checked_in_at=checkin.checked_in_at, name=name, branch=branch)
