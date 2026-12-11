"""Uygulama fabrikası: create_app(config)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles

# Modeller içe aktarılınca tablolar Base'e kaydolur.
from app import models as _models  # noqa: F401  # pylint: disable=unused-import
from app.ai.clock import RealClock
from app.ai.providers import build_client
from app.config import Config
from app.db import Base, make_engine, make_session_factory, make_write_session_factory
from app.security import RedirectTo
from app.services.errors import ForbiddenError, NotFoundError
from app.web import admin_routes, ai_routes, auth, catalog_routes, pages, service_routes
from app.web.templating import BASE_DIR, render

ERROR_TEXTS = {
    403: "Bu sayfayı görüntüleme yetkiniz yok.",
    404: "Aradığınız sayfa bulunamadı.",
}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    # Harici kaynak yok (çevrimdışı çalışabilir); satır içi betik ve stil yok.
    "Content-Security-Policy": "default-src 'self'",
}


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config.from_env()
    engine = make_engine(config.database_url)
    Base.metadata.create_all(engine)

    app = FastAPI(title="Teknik Servis", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.config = config
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.write_session_factory = make_write_session_factory(engine)
    app.state.clock = RealClock()
    app.state.llm = build_client(config, app.state.clock)  # varsayılan: rules (AI'sız)

    app.add_middleware(
        SessionMiddleware,
        secret_key=config.secret_key,
        session_cookie="session",
        max_age=config.session_max_age_s,
        same_site="lax",
        https_only=config.cookie_secure,  # HttpOnly Starlette tarafından her zaman eklenir
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
    app.include_router(auth.router)
    app.include_router(pages.router)
    app.include_router(service_routes.router)
    app.include_router(admin_routes.router)
    app.include_router(catalog_routes.router)
    app.include_router(ai_routes.router)

    @app.exception_handler(RedirectTo)
    async def handle_redirect(_request: Request, exc: RedirectTo):
        return RedirectResponse(exc.url, status_code=303)

    @app.exception_handler(ForbiddenError)
    async def handle_forbidden(request: Request, exc: ForbiddenError):
        return render(request, "error.html", status_code=403, message=str(exc))

    @app.exception_handler(NotFoundError)
    async def handle_not_found(request: Request, _exc: NotFoundError):
        return render(request, "error.html", status_code=404, message=ERROR_TEXTS[404])

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException):
        # Açıklayıcı ama iç ayrıntı içermeyen sayfa; veri sızdırılmaz.
        detail = exc.detail if isinstance(exc.detail, str) else ""
        # Yalnız bizim yazdığımız Türkçe 403 açıklamaları gösterilir; kütüphane metni gösterilmez.
        custom = detail if exc.status_code == 403 and detail not in ("", "Forbidden") else None
        message = custom or ERROR_TEXTS.get(exc.status_code, "İşlem tamamlanamadı.")
        return render(request, "error.html", status_code=exc.status_code, message=message)

    return app
