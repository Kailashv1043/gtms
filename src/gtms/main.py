from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

import gtms.models  # noqa: F401  (registers every table, so all foreign keys resolve)
from gtms.auth import routes as auth_routes
from gtms.auth.deps import LoginRequired
from gtms.auth.security import LoginThrottle
from gtms.config import settings
from gtms.modules.buyers import routes as buyer_routes
from gtms.modules.catalogue import routes as catalogue_routes
from gtms.modules.enquiries import routes as enquiry_routes
from gtms.modules.orders import routes as order_routes
from gtms.modules.quotations import routes as quotation_routes
from gtms.modules.settings import routes as settings_routes
from gtms.modules.suppliers import routes as supplier_routes
from gtms.web import admin
from gtms.web.templating import WEB_DIR


def create_app() -> FastAPI:
    app = FastAPI(title="GTMS", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.login_throttle = LoginThrottle(
        settings.login_max_failures, settings.login_window_seconds
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        session_cookie="gtms_session",
        max_age=settings.session_max_age_seconds,
        same_site="lax",
        https_only=settings.session_cookie_secure,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'",
        )
        if request.url.path.startswith("/admin"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(LoginRequired)
    async def redirect_to_login(request: Request, exc: LoginRequired):
        return RedirectResponse(f"/login?next={quote(exc.next_path)}", status_code=303)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/admin", status_code=303)

    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")
    app.include_router(auth_routes.router)
    # Module routers go before admin.router, whose /admin/{slug} catch-all
    # serves the "planned" page for modules not built yet.
    for router in (
        buyer_routes,
        catalogue_routes,
        enquiry_routes,
        order_routes,
        quotation_routes,
        settings_routes,
        supplier_routes,
    ):
        app.include_router(router.router)
    app.include_router(admin.router)
    return app


app = create_app()
