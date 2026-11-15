from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from gtms.auth.deps import require_owner
from gtms.auth.models import User
from gtms.db import get_db
from gtms.modules.settings.models import CompanySettings, Incoterm
from gtms.web.nav import BY_SLUG
from gtms.web.pages import render

router = APIRouter(prefix="/admin", dependencies=[Depends(require_owner)])


@router.get("", response_class=HTMLResponse)
def dashboard(request: Request, user: User = Depends(require_owner)):
    return render(request, "admin/dashboard.html", user, "dashboard")


@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    company = db.scalar(select(CompanySettings).limit(1))
    incoterms = db.scalars(select(Incoterm).order_by(Incoterm.code)).all()
    return render(
        request, "admin/settings.html", user, "settings", company=company, incoterms=incoterms
    )


@router.get("/{slug}", response_class=HTMLResponse)
def planned_section(slug: str, request: Request, user: User = Depends(require_owner)):
    """Modules not built yet. Built modules register their own routers first."""
    section = BY_SLUG.get(slug)
    if section is None or slug in ("dashboard", "settings"):
        raise HTTPException(status_code=404)
    return render(request, "admin/planned.html", user, slug)
