"""Giriş, çıkış ve parola değiştirme (FR-01, UC-01)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User
from app.security import (
    dummy_hash,
    get_current_user,
    get_db,
    hash_password,
    start_session,
    verify_csrf,
    verify_password,
)
from app.web.templating import render

router = APIRouter()

MIN_PASSWORD_LENGTH = 10


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)  # POST sonrası GET (PRG)


@router.get("/login")
def login_form(request: Request):
    return render(request, "login.html")


@router.post("/login", dependencies=[Depends(verify_csrf)])
def login(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    db: Session = Depends(get_db),
):
    wanted = email.strip().lower()
    user = db.scalars(select(User).where(func.lower(User.email) == wanted)).first()
    # Hesap bulunmasa da doğrulama çalışır; hata mesajı hesabın varlığını ele vermez.
    password_ok = verify_password(user.password_hash if user else dummy_hash(), password)
    if user is None or not password_ok or not user.is_active:
        return render(
            request,
            "login.html",
            status_code=401,
            error="E-posta veya parola hatalı. Bilgileri kontrol edip tekrar deneyin.",
            email=email,
        )
    start_session(request, user)
    return redirect("/password/change" if user.must_change_password else "/dashboard")


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def logout(request: Request):
    request.session.clear()
    return redirect("/login")


@router.get("/password/change")
def password_form(request: Request, user: User = Depends(get_current_user)):
    return render(request, "password_change.html", user=user)


@router.post("/password/change", dependencies=[Depends(verify_csrf)])
def password_change(
    request: Request,
    current_password: str = Form(""),
    new_password: str = Form(""),
    new_password_again: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    errors = []
    if not verify_password(user.password_hash, current_password):
        errors.append("Mevcut parola hatalı.")
    if len(new_password) < MIN_PASSWORD_LENGTH:
        errors.append(f"Yeni parola en az {MIN_PASSWORD_LENGTH} karakter olmalı.")
    if new_password != new_password_again:
        errors.append("Yeni parola iki alanda aynı olmalı.")
    if new_password and new_password == current_password:
        errors.append("Yeni parola mevcut paroladan farklı olmalı.")
    if errors:
        return render(request, "password_change.html", user=user, status_code=400, errors=errors)

    # Eski hash üzerine yazılır: geçici parola artık geçersizdir (AC-01.3).
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    db.commit()
    start_session(request, user)
    request.session["flash"] = "Parolanız değiştirildi."
    return redirect("/dashboard")
