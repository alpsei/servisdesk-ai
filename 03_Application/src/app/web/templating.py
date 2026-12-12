"""Şablon motoru ve ortak bağlam (Jinja2, otomatik HTML kaçırma açık)."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.domain.faults import FAULT_CATEGORIES
from app.domain.money import format_tl
from app.models import User
from app.security import csrf_token
from app.services.clock import format_local
from app.web.labels import field_label, localize

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")

ROLE_LABELS = {"ADMIN": "Yönetici", "TECHNICIAN": "Teknisyen", "CUSTOMER": "Müşteri"}

# Gezinme rol bazlıdır (yalnız kullanılabilir bağlantılar). Sonraki dilimler satır ekler.
STAFF_NAV = [
    ("Panel", "/dashboard"),
    ("Yeni servis kaydı", "/services/new"),
    ("Servisler", "/services"),
    ("Katalog", "/catalog"),
    ("Donanım arama", "/search"),
    ("AI arama", "/ai-search"),
    ("Geçmiş analizi", "/history-analysis"),
]
NAV = {
    "ADMIN": [*STAFF_NAV, ("Personel", "/admin/staff"), ("İstatistikler", "/admin/stats")],
    "TECHNICIAN": STAFF_NAV,
    "CUSTOMER": [
        ("Servislerim", "/my/services"),
        ("Katalog", "/catalog"),
        ("Donanım arama", "/search"),
        ("AI arama", "/ai-search"),
    ],
}

# Durum etiketi ve rozet sınıfı (DESIGN_SYSTEM §4): renk tek başına anlam taşımaz, metin vardır.
STATUS_LABELS = {
    "RECEIVED": ("Teslim alındı", "gray"),
    "DIAGNOSING": ("Arıza inceleniyor", "blue"),
    "AWAITING_APPROVAL": ("Müşteri onayı bekleniyor", "orange"),
    "APPROVED": ("Tamir onaylandı", "lime"),
    "IN_REPAIR": ("Tamirde", "navy"),
    "READY": ("Teslime hazır", "green"),
    "DELIVERED": ("Teslim edildi", "darkgreen"),
    "RETURNED_UNREPAIRED": ("Tamirsiz iade edildi", "darkgray"),
}
templates.env.globals["FAULT_CATEGORIES"] = FAULT_CATEGORIES
templates.env.filters["tl"] = format_tl  # tutarlar ekranda yalnız format_tl ile gösterilir
templates.env.filters["field_label"] = field_label
templates.env.filters["localize"] = localize
templates.env.filters["local_dt"] = format_local  # saatler ekranda Europe/Istanbul
templates.env.filters["status_label"] = lambda s: STATUS_LABELS[s][0]
templates.env.filters["status_class"] = lambda s: STATUS_LABELS[s][1]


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
