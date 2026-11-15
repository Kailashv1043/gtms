import uuid
from typing import Annotated

from fastapi import Depends, Form, HTTPException, Request
from sqlalchemy.orm import Session

from gtms.auth.models import User
from gtms.auth.security import new_csrf_token, tokens_match
from gtms.auth.service import is_owner
from gtms.db import get_db

SESSION_USER_KEY = "user_id"
SESSION_CSRF_KEY = "csrf"


class LoginRequired(Exception):
    """Raised by `require_owner`; the app turns it into a redirect to /login."""

    def __init__(self, next_path: str) -> None:
        self.next_path = next_path


def csrf_token(request: Request) -> str:
    """The session's CSRF token, created on first use. Templates put it in a
    hidden `csrf_token` field on every form."""
    token = request.session.get(SESSION_CSRF_KEY)
    if not token:
        token = new_csrf_token()
        request.session[SESSION_CSRF_KEY] = token
    return token


def verify_csrf(request: Request, csrf_token: Annotated[str, Form()] = "") -> None:
    """Every state-changing form route depends on this (enforced by a test)."""
    if not tokens_match(csrf_token, request.session.get(SESSION_CSRF_KEY)):
        raise HTTPException(status_code=403, detail="Your session expired. Reload and try again.")


def current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    raw = request.session.get(SESSION_USER_KEY)
    if not raw:
        return None
    try:
        user = db.get(User, uuid.UUID(raw))
    except ValueError:
        return None
    return user if user and user.is_active else None


def require_owner(
    request: Request,
    user: User | None = Depends(current_user),
    db: Session = Depends(get_db),
) -> User:
    if user is None or not is_owner(db, user):
        raise LoginRequired(request.url.path)
    return user
