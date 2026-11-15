import os
import re

os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from gtms.config import settings  # noqa: E402

# Point the whole app at the test database before any engine is created.
settings.database_url = settings.test_database_url

from gtms.auth.service import create_owner  # noqa: E402
from gtms.db import get_engine, get_session  # noqa: E402
from gtms.main import create_app  # noqa: E402
from gtms.models import Base  # noqa: E402

OWNER_EMAIL = "owner@example.com"
OWNER_PASSWORD = "correct horse battery"


def alembic_config() -> Config:
    cfg = Config("alembic.ini")
    cfg.attributes["database_url"] = settings.test_database_url
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    """Build the test schema from the real migrations, not create_all, so the
    migrations themselves are exercised on every test run."""
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield
    get_engine().dispose()


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db():
    with get_session() as session:
        yield session


@pytest.fixture
def owner(db):
    user = create_owner(db, email=OWNER_EMAIL, name="Test Owner", password=OWNER_PASSWORD)
    db.commit()
    return user


@pytest.fixture
def client():
    with TestClient(create_app(), follow_redirects=False) as c:
        yield c


def csrf_from(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "page has no CSRF token"
    return match.group(1)


def sign_in(client: TestClient, email: str = OWNER_EMAIL, password: str = OWNER_PASSWORD):
    token = csrf_from(client.get("/login").text)
    return client.post(
        "/login",
        data={"email": email, "password": password, "csrf_token": token, "next": "/admin"},
    )


@pytest.fixture
def signed_in(client, owner):
    response = sign_in(client)
    assert response.status_code == 303
    return client


def post_form(client: TestClient, url: str, data: dict):
    """POST a form as the signed-in owner, with the session's CSRF token."""
    token = csrf_from(client.get("/admin").text)
    return client.post(url, data={**data, "csrf_token": token})


def location_id(response) -> str:
    """The record id at the end of a redirect, e.g. /admin/buyers/<id>."""
    assert response.status_code == 303, response.text[:500]
    return response.headers["location"].rstrip("/").split("/")[-1].split("#")[0]
