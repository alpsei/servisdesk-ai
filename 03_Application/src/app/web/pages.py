"""Rol bazlı panel ve sağlık denetimi."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from app.models import User
from app.security import require_user
from app.web.templating import render

router = APIRouter()


@router.get("/")
def home():
    return RedirectResponse("/dashboard", status_code=303)


@router.get("/dashboard")
def dashboard(request: Request, user: User = Depends(require_user)):
    return render(request, "dashboard.html", user=user)


@router.get("/health")
def health():
    return {"status": "ok"}  # veri içermez; herkese açık
