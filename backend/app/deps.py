from typing import Annotated

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.security import COOKIE_NAME, read_session_token, session_matches

Db = Annotated[Session, Depends(get_db)]


def current_user(db: Db, session: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None) -> User:
    claims = read_session_token(session) if session else None
    user = db.get(User, claims[0]) if claims else None
    if user is None or not session_matches(user, claims[1]):
        raise HTTPException(401, "Please log in first.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def current_staff(user: CurrentUser) -> User:
    if user.role not in ("admin", "owner"):
        raise HTTPException(403, "This page is for admins only.")
    return user


Staff = Annotated[User, Depends(current_staff)]


def check_branch_access(staff: User, branch_id: int) -> None:
    if staff.role != "owner" and staff.admin_branch_id != branch_id:
        raise HTTPException(403, "You can only manage your own branch.")
