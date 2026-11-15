import math
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from gtms.auth.models import User
from gtms.web.nav import BY_SLUG, SECTIONS
from gtms.web.templating import FLASH_KEY, templates

PER_PAGE = 50


def render(
    request: Request,
    template: str,
    user: User,
    section: str,
    status_code: int = 200,
    **context: Any,
):
    return templates.TemplateResponse(
        request,
        template,
        {"user": user, "sections": SECTIONS, "section": BY_SLUG[section], **context},
        status_code=status_code,
    )


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def flash(request: Request, message: str, kind: str = "success") -> None:
    request.session[FLASH_KEY] = [
        *request.session.get(FLASH_KEY, []),
        {"kind": kind, "message": message},
    ]


@dataclass
class Page:
    items: list[Any]
    page: int
    pages: int
    total: int


def paginate(db: Session, stmt: Select, page: int, per_page: int = PER_PAGE) -> Page:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    pages = max(1, math.ceil(total / per_page))
    page = min(max(1, page), pages)
    items = list(db.scalars(stmt.limit(per_page).offset((page - 1) * per_page)))
    return Page(items=items, page=page, pages=pages, total=total)
