from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from gtms.auth.deps import require_owner, verify_csrf
from gtms.auth.models import User
from gtms.db import get_db
from gtms.modules.settings import service
from gtms.modules.settings.schemas import CompanyForm
from gtms.web.forms import parse_form
from gtms.web.pages import flash, redirect, render

router = APIRouter(prefix="/admin/settings", dependencies=[Depends(require_owner)])
SECTION = "settings"


@router.get("/company", response_class=HTMLResponse)
def company_edit(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    company = service.get_company(db)
    values = (
        {f: getattr(company, f) for f in CompanyForm.model_fields}
        if company
        else {"display_name": "Laxman & Co", "base_currency": "INR"}
    )
    return render(request, "settings/company_form.html", user, SECTION, values=values, errors={})


@router.post("/company", dependencies=[Depends(verify_csrf)])
async def company_save(
    request: Request, user: User = Depends(require_owner), db: Session = Depends(get_db)
):
    model, errors, values = await parse_form(request, CompanyForm)
    if model:
        service.save_company(db, model, user.id)
        db.commit()
        flash(request, "Company details saved.")
        return redirect("/admin/settings")
    return render(
        request,
        "settings/company_form.html",
        user,
        SECTION,
        status_code=422,
        values=values,
        errors=errors,
    )
