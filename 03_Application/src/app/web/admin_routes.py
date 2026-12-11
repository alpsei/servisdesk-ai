"""Yönetici ekranları: personel (FR-19), istatistik (FR-18); geçmiş analizi (FR-16)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy.orm import Session

from app.domain.errors import DomainError
from app.domain.faults import FAULT_CATEGORIES
from app.models import User
from app.security import get_db, require_role, verify_csrf
from app.services import staff
from app.services.stats import admin_stats, analyze_similar_faults
from app.web.templating import render

router = APIRouter()
admin_only = require_role("ADMIN")
staff_only = require_role("ADMIN", "TECHNICIAN")


@router.get("/admin/staff")
def staff_page(request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return render(
        request,
        "admin_staff.html",
        user=user,
        technicians=staff.list_technicians(db, user),
        form={},
    )


@router.post("/admin/staff", dependencies=[Depends(verify_csrf)])
def staff_create(
    request: Request,
    email: str = Form(""),
    full_name: str = Form(""),
    user: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    try:
        created = staff.create_technician(
            request.app.state.write_session_factory, user, email, full_name
        )
    except DomainError as exc:
        return render(
            request,
            "admin_staff.html",
            user=user,
            technicians=staff.list_technicians(db, user),
            form={"email": email, "full_name": full_name},
            error=str(exc),
            status_code=400,
        )
    response = render(
        request,
        "admin_staff.html",
        user=user,
        technicians=staff.list_technicians(db, user),
        form={},
        created=created,
    )
    response.headers["Cache-Control"] = "no-store"  # geçici parola bir kez gösterilir
    return response


@router.get("/admin/stats")
def stats_page(request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return render(request, "admin_stats.html", user=user, stats=admin_stats(db, user))


@router.get("/history-analysis")
def history_page(
    request: Request,
    category: str = "",
    device_type: str = "",
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    try:
        result = analyze_similar_faults(db, user, category, device_type) if category else None
        error = None
    except DomainError as exc:
        result, error = None, str(exc)
    return render(
        request,
        "history_analysis.html",
        user=user,
        result=result,
        category=category,
        device_type=device_type,
        categories=FAULT_CATEGORIES,
        error=error,
        status_code=400 if error else 200,
    )
