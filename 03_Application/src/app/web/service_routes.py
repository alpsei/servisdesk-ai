"""Servis akışı ekranları (FR-02..FR-08, FR-17). Rol/rota matrisi: ARCHITECTURE §8."""

from __future__ import annotations

from collections.abc import Callable
from itertools import zip_longest

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.domain.errors import DomainError, StockError, TransitionError, ValidationError
from app.domain.money import percent_to_bp, tl_to_kurus
from app.models import User
from app.security import get_db, require_role, verify_csrf
from app.services import service_flow as flow
from app.services.queries import (
    find_customer_by_email,
    get_service_detail,
    list_my_services,
    list_services,
)
from app.services.staff import list_technicians
from app.web.templating import STATUS_LABELS, render

router = APIRouter()
staff_only = require_role("ADMIN", "TECHNICIAN")
admin_only = require_role("ADMIN")
customer_only = require_role("CUSTOMER")
csrf = Depends(verify_csrf)
QUOTE_ROWS = 4


def _write_factory(request: Request):
    return request.app.state.write_session_factory


def _go(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)  # POST sonrası GET


def _error_status(exc: DomainError) -> int:
    """Doğrulama hatası 400; durum/stok çatışması 409."""
    return 409 if isinstance(exc, (TransitionError, StockError)) else 400


def _detail_page(request, user, db, tracking_no, status_code=200, **ctx):
    detail = get_service_detail(db, user, tracking_no)
    template = "my_service_detail.html" if user.role == "CUSTOMER" else "service_detail.html"
    technicians = list_technicians(db, user) if user.role == "ADMIN" else []
    return render(
        request,
        template,
        user=user,
        detail=detail,
        technicians=technicians,
        status_code=status_code,
        **ctx,
    )


def _run(
    request: Request,
    user: User,
    db: Session,
    tracking_no: str,
    success: str,
    action: Callable,
    quote_form: dict | None = None,
):
    """Eylemi çalıştırır; alan hatasında sayfayı açıklayıcı iletiyle (kayıt değişmeden) gösterir."""
    try:
        action()
    except DomainError as exc:
        return _detail_page(
            request,
            user,
            db,
            tracking_no,
            status_code=_error_status(exc),
            error=str(exc),
            quote_form=quote_form,  # girilen değerler formda kalır (DEF-04)
        )
    request.session["flash"] = success
    return _go(f"/services/{tracking_no}")


# --------------------------------------------------------------------------- personel
@router.get("/services")
def services_list(
    request: Request,
    status: str = "",
    q: str = "",
    page: int = 1,
    mine: bool = False,
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    status = status if status in STATUS_LABELS else ""
    rows = list_services(db, user, status or None, q, page, mine)
    return render(
        request,
        "services_list.html",
        user=user,
        rows=rows,
        status=status,
        q=q,
        page=page,
        mine=mine,
        statuses=STATUS_LABELS,
    )


@router.get("/services/new")
def service_new_form(request: Request, user: User = Depends(staff_only)):
    return render(request, "service_new.html", user=user, form={})


@router.get("/customers/lookup")
def customer_lookup(
    request: Request,
    email: str = "",
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    """HTMX parçası: e-posta kayıtlıysa mevcut müşteri kullanılacağını bildirir."""
    customer = find_customer_by_email(db, email) if email.strip() else None
    return render(request, "customer_lookup.html", user=user, customer=customer, email=email)


NEW_REQUEST_FIELDS = (
    "first_name",
    "last_name",
    "phone",
    "email",
    "device_type",
    "brand",
    "model",
    "serial_no",
    "expected_delivery_date",
    "fault_description",
    "fault_category",
)


@router.post("/services/new", dependencies=[csrf])
async def service_new(request: Request, user: User = Depends(staff_only)):
    submitted = await request.form()  # yalnız bilinen alanlar okunur; fazlalıklar yok sayılır
    form = {name: str(submitted.get(name, "")) for name in NEW_REQUEST_FIELDS}
    try:
        created = flow.create_request(
            _write_factory(request),
            user,
            flow.NewCustomer(form["first_name"], form["last_name"], form["phone"], form["email"]),
            flow.DeviceInfo(
                form["device_type"],
                form["brand"],
                form["model"],
                form["serial_no"],
                form["fault_category"],
            ),
            form["fault_description"],
            form["expected_delivery_date"],
        )
    except DomainError as exc:
        return render(
            request,
            "service_new.html",
            user=user,
            form=form,
            error=str(exc),
            status_code=_error_status(exc),
        )
    response = render(request, "service_created.html", user=user, created=created)
    response.headers["Cache-Control"] = "no-store"  # geçici parola bir kez gösterilir
    return response


@router.get("/services/{tracking_no}")
def service_detail(
    request: Request,
    tracking_no: str,
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    return _detail_page(request, user, db, tracking_no)


@router.post("/services/{tracking_no}/assign", dependencies=[csrf])
def assign(
    request: Request,
    tracking_no: str,
    technician: str = Form(""),
    user: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    return _run(
        request,
        user,
        db,
        tracking_no,
        "Teknisyen atandı.",
        lambda: flow.assign_technician(_write_factory(request), user, tracking_no, technician),
    )


@router.post("/services/{tracking_no}/diagnosis", dependencies=[csrf])
def diagnosis(
    request: Request,
    tracking_no: str,
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    return _run(
        request,
        user,
        db,
        tracking_no,
        "Arıza incelemesi başladı.",
        lambda: flow.start_diagnosis(_write_factory(request), user, tracking_no),
    )


def _parse_lines(codes: list[str], quantities: list[str]) -> list[tuple[str, int]]:
    lines = []
    for code, qty in zip(codes, quantities, strict=False):
        if not code.strip() and not qty.strip():
            continue  # boş satır
        if not code.strip():
            raise ValidationError("Ürün kodu zorunludur.")
        try:
            lines.append((code.strip(), int(qty.strip())))
        except ValueError as exc:
            raise ValidationError("Adet tamsayı olmalı.") from exc
    return lines


@router.post("/services/{tracking_no}/quote", dependencies=[csrf])
def quote(
    request: Request,
    tracking_no: str,
    product_code: list[str] = Form([]),
    qty: list[str] = Form([]),
    labor: str = Form(""),
    discount: str = Form("0"),
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    def action():
        flow.create_quote(
            _write_factory(request),
            user,
            tracking_no,
            _parse_lines(product_code, qty),
            tl_to_kurus(labor or "0"),
            percent_to_bp(discount or "0"),
            submit=True,
        )

    entered = {
        "rows": list(zip_longest(product_code, qty, fillvalue=""))[:QUOTE_ROWS],
        "labor": labor,
        "discount": discount,
    }
    return _run(
        request,
        user,
        db,
        tracking_no,
        "Teklif kaydedildi ve müşteri onayına gönderildi.",
        action,
        quote_form=entered,
    )


@router.post("/services/{tracking_no}/transition", dependencies=[csrf])
def transition(
    request: Request,
    tracking_no: str,
    to: str = Form(""),
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    factory = _write_factory(request)
    actions = {
        "IN_REPAIR": ("Tamir başladı.", lambda: flow.start_repair(factory, user, tracking_no)),
        "READY": ("Cihaz teslime hazır.", lambda: flow.mark_ready(factory, user, tracking_no)),
    }
    if to not in actions:  # yalnız bu iki geçiş buradan; diğerlerinin kendi uç noktası var
        return _detail_page(
            request,
            user,
            db,
            tracking_no,
            status_code=400,
            error="Bu durum değişikliği desteklenmiyor.",
        )
    success, action = actions[to]
    return _run(request, user, db, tracking_no, success, action)


@router.post("/services/{tracking_no}/parts", dependencies=[csrf])
def parts(
    request: Request,
    tracking_no: str,
    product_code: str = Form(""),
    qty: str = Form(""),
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    def action():
        try:
            amount = int(qty.strip())
        except ValueError as exc:
            raise ValidationError("Adet tamsayı olmalı.") from exc
        flow.use_part(_write_factory(request), user, tracking_no, product_code.strip(), amount)

    return _run(request, user, db, tracking_no, "Parça kullanımı kaydedildi.", action)


@router.post("/services/{tracking_no}/payments", dependencies=[csrf])
def payments(
    request: Request,
    tracking_no: str,
    amount: str = Form(""),
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    return _run(
        request,
        user,
        db,
        tracking_no,
        "Ödeme kaydedildi.",
        lambda: flow.record_payment(
            _write_factory(request), user, tracking_no, tl_to_kurus(amount)
        ),
    )


@router.post("/services/{tracking_no}/deliver", dependencies=[csrf])
def deliver(
    request: Request,
    tracking_no: str,
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    return _run(
        request,
        user,
        db,
        tracking_no,
        "Cihaz teslim edildi; kayıt kapandı.",
        lambda: flow.deliver(_write_factory(request), user, tracking_no),
    )


@router.post("/services/{tracking_no}/return", dependencies=[csrf])
def return_unrepaired(
    request: Request,
    tracking_no: str,
    reason: str = Form(""),
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    return _run(
        request,
        user,
        db,
        tracking_no,
        "Cihaz tamirsiz iade edildi; kayıt kapandı.",
        lambda: flow.return_unrepaired(_write_factory(request), user, tracking_no, reason),
    )


# --------------------------------------------------------------------------- müşteri
@router.get("/my/services")
def my_services(
    request: Request, user: User = Depends(customer_only), db: Session = Depends(get_db)
):
    return render(request, "my_services.html", user=user, services=list_my_services(db, user))


@router.get("/my/services/{tracking_no}")
def my_service_detail(
    request: Request,
    tracking_no: str,
    user: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    return _detail_page(request, user, db, tracking_no)


@router.post("/my/services/{tracking_no}/quote/decision", dependencies=[csrf])
def quote_decision(
    request: Request,
    tracking_no: str,
    decision: str = Form(""),
    reason: str = Form(""),
    user: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    """Müşteri kendi güncel teklifini onaylar veya reddeder (ADR-10)."""
    if decision not in ("approve", "reject"):
        return _detail_page(
            request, user, db, tracking_no, status_code=400, error="Geçersiz karar."
        )
    try:
        if decision == "approve":
            flow.customer_approve(_write_factory(request), user, tracking_no)
        else:
            flow.customer_reject(_write_factory(request), user, tracking_no, reason)
    except DomainError as exc:
        return _detail_page(
            request, user, db, tracking_no, status_code=_error_status(exc), error=str(exc)
        )
    request.session["flash"] = (
        "Teklif onaylandı. Tamir başlayabilir."
        if decision == "approve"
        else "Teklifi reddettiniz. Kayıt tamirsiz iade olarak kapatıldı."
    )
    return _go(f"/my/services/{tracking_no}")
