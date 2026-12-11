"""Personel hesabı yönetimi (FR-19): yalnız yönetici; geçici parola bir kez gösterilir."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.errors import ValidationError
from app.models import User
from app.security import generate_temp_password, hash_password
from app.services.permissions import require_admin
from app.services.service_flow import Factory
from app.services.uow import write_transaction

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@dataclass(frozen=True)
class StaffCreated:
    email: str
    full_name: str
    temp_password: str = field(repr=False)  # yalnız bir kez gösterilir


def create_technician(factory: Factory, actor: User, email: str, full_name: str) -> StaffCreated:
    with write_transaction(factory) as db:
        require_admin(actor)
        address = (email or "").strip().lower()
        name = (full_name or "").strip()
        if not _EMAIL.fullmatch(address) or not name:
            raise ValidationError("Geçerli bir e-posta ve ad soyad girin.")
        if db.scalars(select(User).where(func.lower(User.email) == address)).first():
            raise ValidationError("Bu e-posta ile kayıtlı bir hesap var.")
        password = generate_temp_password()
        db.add(
            User(
                email=address,
                password_hash=hash_password(password),
                role="TECHNICIAN",
                full_name=name,
                must_change_password=True,
            )
        )
        return StaffCreated(address, name, password)


def list_technicians(db: Session, actor: User) -> list[User]:
    """Atanabilecek (aktif) teknisyenler; personel görür, müşteri göremez."""
    if actor.role == "CUSTOMER":
        require_admin(actor)
    return list(
        db.scalars(
            select(User)
            .where(User.role == "TECHNICIAN", User.is_active.is_(True))
            .order_by(User.full_name)
        )
    )
