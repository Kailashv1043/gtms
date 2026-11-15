from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.auth.deps import SESSION_USER_KEY, current_user, verify_csrf
from gtms.auth.models import User
from gtms.auth.service import authenticate, normalize_email
from gtms.db import get_db
from gtms.web.templating import templates

router = APIRouter()


def safe_next(path: str | None) -> str:
    """Only redirect back inside the admin, never to another site."""
    if path and path.startswith("/admin") and not path.startswith("//"):
        return path
    return "/admin"


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/login", response_class=HTMLResponse)
def login_form(
    request: Request,
    next: str | None = None,
    user: User | None = Depends(current_user),
):
    if user is not None:
        return RedirectResponse(safe_next(next), status_code=303)
    return templates.TemplateResponse(request, "login.html", {"next": safe_next(next)})


@router.post("/login", response_class=HTMLResponse, dependencies=[Depends(verify_csrf)])
def login(
    request: Request,
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
    next: Annotated[str, Form()] = "/admin",
    db: Session = Depends(get_db),
):
    throttle = request.app.state.login_throttle
    key = client_key(request)
    context = {"next": safe_next(next), "email": email}

    wait = throttle.retry_after(key)
    if wait:
        minutes = max(1, round(wait / 60))
        context["error"] = f"Too many failed sign-ins. Try again in {minutes} minutes."
        return templates.TemplateResponse(request, "login.html", context, status_code=429)

    user = authenticate(db, email, password)
    if user is None:
        throttle.record_failure(key)
        record(
            db,
            "auth.login_failed",
            ip_address=key,
            details={"email": normalize_email(email)},
        )
        db.commit()
        context["error"] = "Email or password is incorrect."
        return templates.TemplateResponse(request, "login.html", context, status_code=401)

    throttle.reset(key)
    record(
        db, "auth.login", actor_id=user.id, entity_type="user", entity_id=user.id, ip_address=key
    )
    db.commit()
    # Start a fresh session so no pre-login state (or token) carries over.
    request.session.clear()
    request.session[SESSION_USER_KEY] = str(user.id)
    return RedirectResponse(safe_next(next), status_code=303)


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def logout(
    request: Request,
    user: User | None = Depends(current_user),
    db: Session = Depends(get_db),
):
    if user is not None:
        record(db, "auth.logout", actor_id=user.id, ip_address=client_key(request))
        db.commit()
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
