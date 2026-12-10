"""Rol bazlı panel ve sağlık denetimi."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.models import User
from app.security import get_db, require_user
from app.services.queries import count_pending_quotes
from app.web.templating import render

router = APIRouter()


@router.get("/")
def home():
    return RedirectResponse("/dashboard", status_code=303)


@router.get("/dashboard")
def dashboard(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    pending = count_pending_quotes(db, user) if user.role == "CUSTOMER" else 0
    return render(request, "dashboard.html", user=user, pending_quotes=pending)


@router.get("/health")
def health():
    return {"status": "ok"}  # veri içermez; herkese açık
