"""Katalog ekranları ve donanım arama (ARCHITECTURE §8). Arama kural tabanlıdır; LLM yoktur."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.domain.errors import DomainError
from app.models import CATEGORIES, DEVICE_TYPES, User
from app.security import get_db, require_role, verify_csrf
from app.services import catalog
from app.services.permissions import require_admin
from app.web.templating import render

router = APIRouter()
any_user = require_role("ADMIN", "TECHNICIAN", "CUSTOMER")
admin_only = require_role("ADMIN")


@router.get("/catalog")
def catalog_page(
    request: Request,
    q: str = "",
    category: str = "",
    in_stock: str = "",
    user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    try:
        products, error = catalog.list_products(db, user, q, category, bool(in_stock)), None
    except DomainError as exc:
        products, error = [], str(exc)
    inactive_products, inactive_devices, events = [], [], []
    if user.role == "ADMIN":
        inactive_products, inactive_devices = catalog.list_inactive(db, user)
        events = catalog.recent_events(db, user)
    return render(
        request,
        "catalog.html",
        user=user,
        inactive_products=inactive_products,
        inactive_devices=inactive_devices,
        events=events,
        products=products,
        devices=catalog.list_devices(db, user, q),
        q=q,
        category=category,
        in_stock=bool(in_stock),
        categories=CATEGORIES,
        error=error,
        status_code=400 if error else 200,
    )


def _product_page(request, db, user, code, *, error=None, status_code=200, form=None):
    require_admin(user)
    product = catalog.get_product(db, code)
    return render(
        request,
        "catalog_product.html",
        user=user,
        product=product,
        audit=catalog.recent_audit(db, user, product.id),
        describe=catalog.describe_audit,
        form=form or {},
        error=error,
        status_code=status_code,
    )


NEW_FIELDS = {
    "product": (
        "category",
        "brand",
        "model",
        "part_number",
        "price",
        "stock",
        "specs",
        "source_url",
    ),
    "device": ("device_type", "brand", "model", "model_code", "specs", "source_url"),
}


def _new_page(request, user, kind, *, form=None, error=None, status_code=200):
    return render(
        request,
        "catalog_new.html",
        user=user,
        kind=kind,
        form=form or {},
        error=error,
        categories=CATEGORIES,
        device_types=DEVICE_TYPES,
        status_code=status_code,
    )


@router.get("/catalog/products/new")
def product_new_page(request: Request, user: User = Depends(admin_only)):
    return _new_page(request, user, "product")


@router.get("/catalog/devices/new")
def device_new_page(request: Request, user: User = Depends(admin_only)):
    return _new_page(request, user, "device")


async def _create(request: Request, user: User, kind: str):
    submitted = await request.form()  # yalnız bilinen alanlar okunur; fazlalıklar yok sayılır
    form = {name: str(submitted.get(name, "")) for name in NEW_FIELDS[kind]}
    create = catalog.create_product if kind == "product" else catalog.create_device
    try:
        code = create(request.app.state.write_session_factory, user, form)
    except DomainError as exc:
        return _new_page(request, user, kind, form=form, error=str(exc), status_code=400)
    request.session["flash"] = f"Oluşturuldu: {code}"
    return RedirectResponse("/catalog", status_code=303)


@router.post("/catalog/products/new", dependencies=[Depends(verify_csrf)])
async def product_create(request: Request, user: User = Depends(admin_only)):
    return await _create(request, user, "product")


@router.post("/catalog/devices/new", dependencies=[Depends(verify_csrf)])
async def device_create(request: Request, user: User = Depends(admin_only)):
    return await _create(request, user, "device")


def _toggle(request: Request, user: User, entity: str, code: str, active: str):
    changed = catalog.set_active(
        request.app.state.write_session_factory, user, entity, code, active == "1"
    )
    verb = "etkinleştirildi" if active == "1" else "pasife alındı"
    request.session["flash"] = f"{code} {verb}." if changed else "Değişiklik yok."
    return RedirectResponse("/catalog", status_code=303)


@router.post("/catalog/products/{code}/active", dependencies=[Depends(verify_csrf)])
def product_active(request: Request, code: str, active: str = Form("0"), user=Depends(admin_only)):
    return _toggle(request, user, "PRODUCT", code, active)


@router.post("/catalog/devices/{code}/active", dependencies=[Depends(verify_csrf)])
def device_active(request: Request, code: str, active: str = Form("0"), user=Depends(admin_only)):
    return _toggle(request, user, "DEVICE", code, active)


@router.get("/catalog/products/{code}")
def product_edit_page(
    request: Request, code: str, user: User = Depends(admin_only), db: Session = Depends(get_db)
):
    return _product_page(request, db, user, code)


@router.post("/catalog/products/{code}", dependencies=[Depends(verify_csrf)])
def product_update(
    request: Request,
    code: str,
    price: str = Form(""),
    stock: str = Form(""),
    user: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    try:
        entries = catalog.update_product(
            request.app.state.write_session_factory, user, code, price, stock
        )
    except DomainError as exc:
        return _product_page(
            request,
            db,
            user,
            code,
            error=str(exc),
            status_code=400,
            form={"price": price, "stock": stock},
        )
    request.session["flash"] = (
        "Güncellendi: " + "; ".join(catalog.describe_audit(e) for e in entries)
        if entries
        else "Değişiklik yok."
    )
    return RedirectResponse(f"/catalog/products/{code}", status_code=303)


@router.get("/search/compare")
def compare_page(
    request: Request,
    device: str = "",
    codes: str = "",
    user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    result, error = None, None
    if codes:
        try:
            result = catalog.compare_products(
                db, user, device_code=device, codes=codes.replace(",", " ").split()
            )
        except DomainError as exc:
            error = str(exc)
    return render(
        request,
        "compare.html",
        user=user,
        result=result,
        devices=catalog.list_devices(db, user),
        form={"device": device, "codes": codes},
        error=error,
        status_code=400 if error else 200,
    )


@router.get("/search")
def search_page(
    request: Request,
    device: str = "",
    category: str = "",
    budget: str = "",
    target_gb: str = "",
    mode: str = "add",
    in_stock: str = "",
    user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    result, error = None, None
    if category:
        try:
            result = catalog.search_hardware(
                db,
                user,
                device_code=device,
                category=category,
                budget_text=budget,
                target_gb_text=target_gb,
                mode=mode,
                in_stock_only=bool(in_stock),
            )
        except DomainError as exc:
            error = str(exc)
    return render(
        request,
        "search.html",
        user=user,
        result=result,
        devices=catalog.list_devices(db, user),
        form={
            "device": device,
            "category": category,
            "budget": budget,
            "target_gb": target_gb,
            "mode": mode,
            "in_stock": bool(in_stock),
        },
        categories=catalog.SEARCH_CATEGORIES,
        error=error,
        status_code=400 if error else 200,
    )
