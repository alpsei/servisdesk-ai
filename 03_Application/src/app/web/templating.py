"""Şablon motoru ve ortak bağlam (Jinja2, otomatik HTML kaçırma açık)."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.models import User
from app.security import csrf_token

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")

ROLE_LABELS = {"ADMIN": "Yönetici", "TECHNICIAN": "Teknisyen", "CUSTOMER": "Müşteri"}

# Gezinme rol bazlıdır (yalnız kullanılabilir bağlantılar). Sonraki dilimler satır ekler.
NAV = {
    "ADMIN": [("Panel", "/dashboard")],
    "TECHNICIAN": [("Panel", "/dashboard")],
    "CUSTOMER": [("Panel", "/dashboard")],
}


def render(request: Request, name: str, user: User | None = None, status_code: int = 200, **ctx):
    context = {
        "user": user,
        "role_label": ROLE_LABELS.get(user.role) if user else None,
        "nav": NAV.get(user.role, []) if user else [],
        "csrf_token": csrf_token(request),
        "flash": request.session.pop("flash", None),
        "path": request.url.path,
        **ctx,
    }
    return templates.TemplateResponse(request, name, context, status_code=status_code)
