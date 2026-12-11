"""Katalog ekranları ve donanım arama (ARCHITECTURE §8). Arama kural tabanlıdır; LLM yoktur."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.domain.errors import DomainError
from app.models import CATEGORIES, User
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
    return render(
        request,
        "catalog.html",
        user=user,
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
