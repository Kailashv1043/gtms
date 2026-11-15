import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from gtms.audit.models import record
from gtms.modules.settings.models import CompanySettings
from gtms.modules.settings.schemas import CompanyForm

# What a buyer-facing document needs before it can go out without a draft mark.
REQUIRED_FOR_DOCUMENTS = {
    "legal_name": "legal name",
    "address_line1": "address",
    "city": "city",
    "country": "country",
}


def get_company(db: Session) -> CompanySettings | None:
    return db.scalar(select(CompanySettings).limit(1))


def missing_details(company: CompanySettings | None) -> list[str]:
    if company is None:
        return ["company profile"]
    missing = [name for f, name in REQUIRED_FOR_DOCUMENTS.items() if not getattr(company, f)]
    if not (company.phone or company.email):
        missing.append("phone or email")
    return missing


def company_details_complete(company: CompanySettings | None) -> bool:
    return not missing_details(company)


def save_company(db: Session, form: CompanyForm, actor_id: uuid.UUID) -> CompanySettings:
    company = get_company(db) or CompanySettings(display_name=form.display_name)
    changed = []
    for field, value in form.model_dump().items():
        if getattr(company, field, None) != value:
            changed.append(field)
            setattr(company, field, value)
    db.add(company)
    db.flush()
    # Field names only: values (bank details, registrations) stay out of the log.
    record(
        db,
        "company_settings.updated",
        actor_id=actor_id,
        entity_type="company_settings",
        entity_id=company.id,
        details={"fields": changed},
    )
    return company
