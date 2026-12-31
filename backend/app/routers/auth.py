import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Cookie, HTTPException, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock, google
from app.config import get_settings
from app.deps import CurrentUser, Db
from app.mailer import send_mail
from app.models import EmailToken, User
from app.presenters import user_out
from app.schemas import (
    ForgotIn,
    GooglePendingOut,
    LoginIn,
    PhoneIn,
    RegisterIn,
    ResetIn,
    TokenIn,
    UserOut,
)
from app.security import (
    COOKIE_NAME,
    create_session_token,
    hash_password,
    hash_token,
    new_qr_secret,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])
RESET_LIFETIME = timedelta(hours=1)
EMAIL_TAKEN = "This email already has an account. Log in instead."


def set_cookie(response: Response, name: str, value: str, seconds: int, path: str = "/") -> None:
    response.set_cookie(
        name,
        value,
        max_age=seconds,
        httponly=True,
        samesite="lax",
        secure=get_settings().cookie_secure,
        path=path,
    )


def start_session(response: Response, user: User) -> None:
    set_cookie(
        response, COOKIE_NAME, create_session_token(user), get_settings().session_hours * 3600
    )


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email))


def new_email_token(
    db: Session, user: User, purpose: str, lifetime: timedelta, new_email: str | None = None
) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        EmailToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(token),
            new_email=new_email,
            expires_at=clock.now() + lifetime,
        )
    )
    return token


def use_email_token(db: Session, token: str, purpose: str) -> EmailToken:
    row = db.scalar(
        select(EmailToken)
        .where(EmailToken.token_hash == hash_token(token), EmailToken.purpose == purpose)
        .with_for_update()
    )
    now = clock.now()
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise HTTPException(410, "This link has expired. Ask for a new one.")
    row.used_at = now
    return row


@router.post("/register", response_model=UserOut, status_code=201)
def register(data: RegisterIn, response: Response, db: Db) -> UserOut:
    user = User(
        name=data.name,
        email=data.email,
        phone=data.phone,
        password_hash=hash_password(data.password),
        role="member",
        qr_secret=new_qr_secret(),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, EMAIL_TAKEN) from exc
    start_session(response, user)
    return user_out(user)


@router.post("/login", response_model=UserOut)
def login(data: LoginIn, response: Response, db: Db) -> UserOut:
    user = find_by_email(db, data.email)
    if not verify_password(data.password, user.password_hash if user else None):
        raise HTTPException(401, "Wrong email or password.")
    start_session(response, user)
    return user_out(user)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return user_out(user)


# ── Lupa password ──


@router.post("/forgot-password", status_code=204)
def forgot_password(data: ForgotIn, tasks: BackgroundTasks, db: Db) -> None:
    """Jawabannya selalu sama, supaya tidak membocorkan email mana yang punya akun."""
    user = find_by_email(db, data.email)
    if user is None:
        return
    # Satu email per menit untuk alamat yang sama.
    recent = db.scalar(
        select(EmailToken.id).where(
            EmailToken.user_id == user.id,
            EmailToken.purpose == "reset_password",
            EmailToken.expires_at > clock.now() + RESET_LIFETIME - timedelta(minutes=1),
        )
    )
    if recent is not None:
        return
    token = new_email_token(db, user, "reset_password", RESET_LIFETIME)
    db.commit()
    link = f"{get_settings().public_url.rstrip('/')}/reset-password#{token}"
    tasks.add_task(
        send_mail,
        user.email,
        "Choose a new password",
        f"Hi {user.name},\n\nOpen this link to choose a new password. It works for 1 hour.\n\n"
        f"{link}\n\nIf you didn't ask for this, you can ignore this email.",
    )


@router.post("/reset-password", response_model=UserOut)
def reset_password(data: ResetIn, response: Response, db: Db) -> UserOut:
    user = db.get(User, use_email_token(db, data.token, "reset_password").user_id)
    if user.deleted_at is not None:
        raise HTTPException(410, "This link has expired. Ask for a new one.")
    user.password_hash = hash_password(data.password)
    db.commit()
    start_session(response, user)
    return user_out(user)


@router.post("/confirm-email", status_code=204)
def confirm_email(data: TokenIn, db: Db) -> None:
    row = use_email_token(db, data.token, "change_email")
    user = db.get(User, row.user_id)
    if user.deleted_at is not None:
        raise HTTPException(410, "This link has expired. Ask for a new one.")
    user.email = row.new_email
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "Another account already uses this email.") from exc


# ── Google ──


@router.get("/google/start")
def google_start() -> RedirectResponse:
    settings = get_settings()
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(404, "Google login isn’t set up.")
    url, state = google.start()
    response = RedirectResponse(url, 303)
    set_cookie(response, google.STATE_COOKIE, state, 600, "/api/auth/google")
    return response


@router.get("/google/callback")
def google_callback(
    db: Db,
    code: str = "",
    state: str = "",
    expected: Annotated[str | None, Cookie(alias=google.STATE_COOKIE)] = None,
) -> RedirectResponse:
    failed = RedirectResponse("/login?google=failed", 303)
    failed.delete_cookie(google.STATE_COOKIE, path="/api/auth/google")
    if not code or not expected or not secrets.compare_digest(state.encode(), expected.encode()):
        return failed
    try:
        person = google.read_id_token(google.exchange_code(code), nonce=expected)
    except google.GoogleError:
        return failed

    user = db.scalar(select(User).where(User.google_sub == person["sub"]))
    if user is None:
        user = find_by_email(db, person["email"])
        if user is not None:
            if user.google_sub is not None:
                return failed  # emailnya sudah terhubung ke akun Google lain
            # Email yang sama = akun yang sama. Password lamanya dihapus, karena pendaftaran
            # dengan password tidak pernah membuktikan siapa pemilik email ini.
            user.google_sub, user.password_hash = person["sub"], None
            db.commit()

    if user is None:
        response = RedirectResponse("/signup?google=1", 303)
        set_cookie(
            response,
            google.PENDING_COOKIE,
            google.pack_pending(person),
            google.PENDING_MINUTES * 60,
            "/api/auth/google",
        )
    else:
        response = RedirectResponse("/", 303)
        start_session(response, user)
    response.delete_cookie(google.STATE_COOKIE, path="/api/auth/google")
    return response


def pending_person(pending: str | None) -> dict[str, str]:
    person = google.unpack_pending(pending) if pending else None
    if person is None:
        raise HTTPException(410, "Please continue with Google again.")
    return person


Pending = Annotated[str | None, Cookie(alias=google.PENDING_COOKIE)]


@router.get("/google/pending", response_model=GooglePendingOut)
def google_pending(pending: Pending = None) -> dict[str, str]:
    return pending_person(pending)


@router.post("/google/finish", response_model=UserOut, status_code=201)
def google_finish(data: PhoneIn, response: Response, db: Db, pending: Pending = None) -> UserOut:
    person = pending_person(pending)
    user = User(
        name=person["name"],
        email=person["email"],
        phone=data.phone,
        google_sub=person["sub"],
        role="member",
        qr_secret=new_qr_secret(),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, EMAIL_TAKEN) from exc
    response.delete_cookie(google.PENDING_COOKIE, path="/api/auth/google")
    start_session(response, user)
    return user_out(user)
