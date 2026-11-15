from fastapi.routing import APIRoute
from sqlalchemy import select

from gtms.audit.models import AuditLog
from gtms.auth.deps import require_owner, verify_csrf
from gtms.auth.models import User
from gtms.main import create_app
from gtms.web.nav import SECTIONS
from tests.conftest import OWNER_PASSWORD, csrf_from, sign_in


def test_admin_redirects_to_login_without_session(client):
    for section in SECTIONS:
        response = client.get(section.path)
        assert response.status_code == 303, section.path
        assert response.headers["location"].startswith("/login?next=")


def test_sign_in_with_correct_password(client, owner, db):
    response = sign_in(client)
    assert response.status_code == 303
    assert response.headers["location"] == "/admin"
    assert client.get("/admin").status_code == 200
    assert db.scalar(select(AuditLog).where(AuditLog.action == "auth.login")) is not None


def test_sign_in_with_wrong_password(client, owner, db):
    response = sign_in(client, password="wrong password here")
    assert response.status_code == 401
    assert "Email or password is incorrect." in response.text
    assert client.get("/admin").status_code == 303
    assert db.scalar(select(AuditLog).where(AuditLog.action == "auth.login_failed")) is not None


def test_unknown_email_gets_the_same_message(client, owner):
    response = sign_in(client, email="nobody@example.com")
    assert response.status_code == 401
    assert "Email or password is incorrect." in response.text


def test_repeated_failures_are_throttled(client, owner):
    for _ in range(5):
        assert sign_in(client, password="wrong password here").status_code == 401
    response = sign_in(client)  # even the right password waits out the lockout
    assert response.status_code == 429


def test_sign_out_clears_session(signed_in):
    token = csrf_from(signed_in.get("/admin").text)
    response = signed_in.post("/logout", data={"csrf_token": token})
    assert response.status_code == 303
    assert signed_in.get("/admin").status_code == 303


def test_post_without_csrf_token_is_rejected(client, owner):
    client.get("/login")
    response = client.post(
        "/login", data={"email": "owner@example.com", "password": OWNER_PASSWORD}
    )
    assert response.status_code == 403


def api_routes(routes):
    """Every APIRoute, including those inside included routers (which this
    FastAPI version keeps as nested router objects rather than flattening)."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        nested = getattr(route, "original_router", None)
        if nested is not None:
            yield from api_routes(nested.routes)


def test_every_post_route_checks_csrf():
    routes = list(api_routes(create_app().routes))
    writes = [r for r in routes if r.methods & {"POST", "PUT", "PATCH", "DELETE"}]
    assert len(writes) > 20  # guards against this check silently seeing nothing
    for route in writes:
        calls = [d.call for d in route.dependant.dependencies]
        assert verify_csrf in calls, f"{route.path} is missing verify_csrf"


def test_every_admin_route_requires_the_owner():
    for route in api_routes(create_app().routes):
        if route.path.startswith("/admin"):
            calls = [d.call for d in route.dependant.dependencies]
            assert require_owner in calls, f"{route.path} is missing require_owner"


def test_password_is_hashed(owner, db):
    user = db.scalar(select(User))
    assert user.password_hash != OWNER_PASSWORD
    assert user.password_hash.startswith("$argon2")


def test_next_cannot_redirect_off_site(client, owner):
    token = csrf_from(client.get("/login").text)
    response = client.post(
        "/login",
        data={
            "email": "owner@example.com",
            "password": OWNER_PASSWORD,
            "csrf_token": token,
            "next": "//evil.example.com/admin",
        },
    )
    assert response.headers["location"] == "/admin"
