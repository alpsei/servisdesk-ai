"""Rol ve sahiplik denetimleri (ADR-11): personel her serviste, müşteri yalnız kendi kaydında."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.state_machine import STAFF_ROLES
from app.models import Customer, ServiceRequest, User
from app.services.errors import ForbiddenError


def require_staff(actor: User) -> None:
    if actor.role not in STAFF_ROLES:
        raise ForbiddenError("Bu işlem için yetkili personel gerekir.")


def customer_owns(db: Session, actor: User, service: ServiceRequest) -> bool:
    owner_user_id = db.scalar(select(Customer.user_id).where(Customer.id == service.customer_id))
    return actor.role == "CUSTOMER" and owner_user_id == actor.id


def require_access(db: Session, actor: User, service: ServiceRequest) -> None:
    """Personel her kaydı görür; müşteri yalnız kendininkini (başkasınınki 403, veri yok)."""
    if actor.role in STAFF_ROLES:
        return
    if not customer_owns(db, actor, service):
        raise ForbiddenError("Bu kayıt size ait değil.")


def require_admin(actor: User) -> None:
    """Atama, personel hesabı ve istatistik yalnız yöneticiye açıktır (ARCHITECTURE §8)."""
    if actor.role != "ADMIN":
        raise ForbiddenError("Bu işlem yalnız yönetici içindir.")
