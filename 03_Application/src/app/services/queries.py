"""Okuma sorguları. Sahiplik denetimi veri erişiminde yapılır (başkasının kaydı görünmez)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.domain.state_machine import STAFF_ROLES
from app.domain.text import lower_tr
from app.domain.tracking import is_tracking_no
from app.models import (
    Customer,
    Payment,
    Product,
    Quote,
    QuoteLine,
    ServicePart,
    ServiceRequest,
    StatusHistory,
    User,
)
from app.services.errors import ForbiddenError, NotFoundError
from app.services.permissions import require_access

PAGE_SIZE = 20


@dataclass(frozen=True)
class LineView:
    code: str
    name: str
    qty: int
    unit_price_kurus: int

    @property
    def total_kurus(self) -> int:
        return self.qty * self.unit_price_kurus


@dataclass(frozen=True)
class ServiceDetail:  # pylint: disable=too-many-instance-attributes
    service: ServiceRequest
    customer: Customer
    quote: Quote | None  # güncel teklif (varsa)
    quote_lines: list[LineView]
    parts: list[LineView]
    payments: list[Payment]
    history: list[StatusHistory]
    paid_kurus: int
    technician: User | None = None  # atanan teknisyen (bilgi amaçlı, ADR-11)

    @property
    def remaining_kurus(self) -> int:
        return max((self.service.final_amount_kurus or 0) - self.paid_kurus, 0)


def _name(product: Product) -> str:
    return f"{product.brand} {product.model}"


def find_service(db: Session, tracking_no: str) -> ServiceRequest:
    """Biçimi bozuk veya bulunmayan numara → NotFoundError."""
    service = None
    if is_tracking_no(tracking_no):
        service = db.scalars(
            select(ServiceRequest).where(ServiceRequest.tracking_no == tracking_no)
        ).first()
    if service is None:
        raise NotFoundError("Servis kaydı bulunamadı.")
    return service


def get_service_detail(db: Session, actor: User, tracking_no: str) -> ServiceDetail:
    """Başkasının kaydı → ForbiddenError (veri döndürülmez)."""
    service = find_service(db, tracking_no)
    require_access(db, actor, service)

    quote = db.scalars(
        select(Quote).where(Quote.service_id == service.id, Quote.is_current.is_(True))
    ).first()
    quote_lines = []
    if quote is not None:
        rows = db.execute(
            select(QuoteLine, Product)
            .join(Product, Product.id == QuoteLine.product_id)
            .where(QuoteLine.quote_id == quote.id)
            .order_by(QuoteLine.id)
        )
        quote_lines = [LineView(p.code, _name(p), ln.qty, ln.unit_price_kurus) for ln, p in rows]
    part_rows = db.execute(
        select(ServicePart, Product)
        .join(Product, Product.id == ServicePart.product_id)
        .where(ServicePart.service_id == service.id)
        .order_by(ServicePart.id)
    )
    parts = [LineView(p.code, _name(p), sp.qty, sp.unit_price_kurus) for sp, p in part_rows]
    payments = list(
        db.scalars(select(Payment).where(Payment.service_id == service.id).order_by(Payment.id))
    )
    history = list(
        db.scalars(
            select(StatusHistory)
            .where(StatusHistory.service_id == service.id)
            .order_by(StatusHistory.id)
        )
    )
    paid = int(sum(p.amount_kurus for p in payments))
    customer = db.get(Customer, service.customer_id)
    technician = (
        db.get(User, service.assigned_technician_id) if service.assigned_technician_id else None
    )
    return ServiceDetail(
        service, customer, quote, quote_lines, parts, payments, history, paid, technician
    )


def list_services(
    db: Session,
    actor: User,
    status: str | None = None,
    query: str | None = None,
    page: int = 1,
    mine: bool = False,
) -> list[tuple[ServiceRequest, Customer]]:
    """Personel listesi: durum, takip no/soyad ve "benim görevlerim" süzgeci, sayfalı (20)."""
    if actor.role not in STAFF_ROLES:
        raise ForbiddenError("Bu işlem için yetkili personel gerekir.")
    stmt = select(ServiceRequest, Customer).join(
        Customer, Customer.id == ServiceRequest.customer_id
    )
    if status:
        stmt = stmt.where(ServiceRequest.status == status)
    if mine:
        stmt = stmt.where(ServiceRequest.assigned_technician_id == actor.id)
    if query and query.strip():
        like = f"%{lower_tr(query.strip())}%"
        stmt = stmt.where(
            or_(
                func.tr_lower(ServiceRequest.tracking_no).like(like),
                func.tr_lower(Customer.last_name).like(like),
            )
        )
    offset = (max(page, 1) - 1) * PAGE_SIZE
    stmt = stmt.order_by(ServiceRequest.id.desc()).limit(PAGE_SIZE).offset(offset)
    return [tuple(row) for row in db.execute(stmt)]


def list_my_services(db: Session, actor: User) -> list[ServiceRequest]:
    """Müşterinin yalnız kendi kayıtları; sahiplik sorgunun kendisinde uygulanır (FR-17)."""
    if actor.role != "CUSTOMER":
        raise ForbiddenError("Bu liste yalnız müşteriler içindir.")
    stmt = (
        select(ServiceRequest)
        .join(Customer, Customer.id == ServiceRequest.customer_id)
        .where(Customer.user_id == actor.id)
        .order_by(ServiceRequest.id.desc())
    )
    return list(db.scalars(stmt))


def count_pending_quotes(db: Session, actor: User) -> int:
    stmt = (
        select(func.count(ServiceRequest.id))
        .join(Customer, Customer.id == ServiceRequest.customer_id)
        .where(Customer.user_id == actor.id, ServiceRequest.status == "AWAITING_APPROVAL")
    )
    return int(db.scalar(stmt) or 0)


def find_customer_by_email(db: Session, email: str) -> Customer | None:
    return db.scalars(
        select(Customer).where(func.lower(Customer.email) == (email or "").strip().lower())
    ).first()
