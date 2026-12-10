"""Kimlik doğrulama yardımcıları: parola, oturum, CSRF ve rol kontrolü.

Güvenlik kuralları:
- Parolalar argon2id ile hash'lenir; açık metin saklanmaz ve loglanmaz.
- Oturum çerezi imzalıdır; içinde yalnız kullanıcı kimliği ve CSRF belirteci vardır.
- Kullanıcı her istekte veritabanından okunur (pasif hesap hemen düşer).
"""

from __future__ import annotations

import hmac
import secrets
from collections.abc import Iterator
from urllib.parse import urlparse

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.models import User

# --------------------------------------------------------------------------- parola
_hasher = PasswordHasher()  # varsayılan algoritma argon2id

# Okunması karışan karakterler (0/O, 1/l/I) geçici parolada kullanılmaz.
_LOWER = "abcdefghijkmnopqrstuvwxyz"
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_DIGITS = "23456789"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Parola doğruysa True; yanlış veya bozuk hash için False (istisna sızdırmaz)."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def generate_temp_password(length: int = 14) -> str:
    """Kriptografik rastgele geçici parola: en az 12 karakter, büyük/küçük harf ve rakam."""
    if length < 12:
        raise ValueError("Geçici parola en az 12 karakter olmalı.")
    chars = [secrets.choice(_LOWER), secrets.choice(_UPPER), secrets.choice(_DIGITS)]
    pool = _LOWER + _UPPER + _DIGITS
    chars += [secrets.choice(pool) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


# Kullanıcı bulunamasa da hash doğrulaması yapılır: yanıt süresi hesabın varlığını ele vermez.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def dummy_hash() -> str:
    return _DUMMY_HASH


# --------------------------------------------------------------------------- oturum
class RedirectTo(Exception):  # noqa: N818 - hata değil, akış kontrolü
    """Bağımlılıklardan yönlendirme yapmak için; main.py yanıta çevirir."""

    def __init__(self, url: str):
        self.url = url


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as db:
        yield db


def start_session(request: Request, user: User) -> None:
    """Yeni oturum başlatır; eski oturum içeriği (ve CSRF belirteci) atılır."""
    request.session.clear()
    request.session["uid"] = user.id
    request.session["csrf"] = secrets.token_urlsafe(32)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Oturumdaki kullanıcıyı döner; yoksa girişe yönlendirir. Parola kapısı yoktur."""
    user_id = request.session.get("uid")
    user = db.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        request.session.clear()
        raise RedirectTo("/login")
    return user


def require_user(user: User = Depends(get_current_user)) -> User:
    """Korumalı sayfalar için: parolasını değiştirmemiş kullanıcı engellenir (AC-01.2)."""
    if user.must_change_password:
        raise RedirectTo("/password/change")
    return user


def require_role(*roles: str):
    """Rol kontrolü: yetersizse 403 (veri sızdırılmaz)."""

    def dependency(user: User = Depends(require_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403)
        return user

    return dependency


# --------------------------------------------------------------------------- CSRF
def csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


async def verify_csrf(request: Request) -> None:
    """POST istekleri için: form alanı veya X-CSRF-Token başlığı oturumdaki belirteçle eşleşmeli.

    Ek olarak Origin/Referer başlığı varsa aynı sunucuyu göstermeli.
    """
    expected = request.session.get("csrf")
    form = await request.form()
    supplied = form.get("csrf_token") or request.headers.get("x-csrf-token")
    if not expected or not supplied or not hmac.compare_digest(str(supplied), expected):
        raise HTTPException(
            status_code=403, detail="Oturum doğrulanamadı. Sayfayı yenileyip tekrar deneyin."
        )
    origin = request.headers.get("origin") or request.headers.get("referer")
    if origin and urlparse(origin).netloc != request.headers.get("host"):
        raise HTTPException(status_code=403, detail="İstek başka bir siteden geldi.")
