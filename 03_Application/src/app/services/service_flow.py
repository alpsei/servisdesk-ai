"""Servis akışı komutları. Her fonksiyon TEK transaction'dır: durum, stok, ödeme ve denetim
kaydı birlikte yazılır, hata olursa hiçbiri yazılmaz. Durum kuralları domain.state_machine'dedir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.errors import ValidationError
from app.domain.faults import validate_fault_category
from app.domain.payments import validate_payment
from app.domain.pricing import QuoteLine as PricedLine
from app.domain.pricing import QuoteTotals, calculate_quote
from app.domain.state_machine import (
    Status,
    TransitionContext,
    assert_editable,
    assert_parts_allowed,
    assert_quote_allowed,
    check_transition,
)
from app.domain.stock import deduct
from app.domain.tracking import day_prefix, next_tracking_no
from app.domain.validation import validate_fault_description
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
from app.security import generate_temp_password, hash_password
from app.services import clock
from app.services.errors import ForbiddenError
from app.services.hooks import checkpoint
from app.services.permissions import customer_owns, require_admin, require_staff
from app.services.queries import find_service
from app.services.uow import write_transaction

Factory = sessionmaker
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_PHONE = re.compile(r"\+?[0-9\s()-]{7,20}")
DEVICE_TYPES = ("laptop", "desktop")


# --------------------------------------------------------------------------- girdi tipleri
@dataclass(frozen=True)
class NewCustomer:
    first_name: str
    last_name: str
    phone: str
    email: str


@dataclass(frozen=True)
class DeviceInfo:
    device_type: str
    brand: str
    model: str
    serial_no: str
    fault_category: str = ""  # isteğe bağlı; geçmiş analizi eşleşmesi için (ADR-17)


@dataclass(frozen=True)
class RequestCreated:
    tracking_no: str
    customer_created: bool
    temp_password: str | None = field(default=None, repr=False)  # yalnız bir kez gösterilir


# --------------------------------------------------------------------------- yardımcılar
def _required(value: str, label: str) -> str:
    text = (value or "").strip()
    if not text:
        raise ValidationError(f"{label} zorunludur.")
    return text


def _current_quote(db: Session, service: ServiceRequest) -> Quote | None:
    return db.scalars(
        select(Quote).where(
            Quote.service_id == service.id, Quote.is_current.is_(True), Quote.status == "PENDING"
        )
    ).first()


def _paid(db: Session, service: ServiceRequest) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_kurus), 0)).where(
            Payment.service_id == service.id
        )
    )
    return int(total)


def _record_status(
    db: Session,
    actor: User,
    service: ServiceRequest,
    new: Status,
    ctx: TransitionContext,
    note: str | None = None,
) -> None:
    """Geçişi domain'e sorar; izinliyse durumu değiştirir ve denetim satırını yazar."""
    old = service.status
    target = check_transition(old, new, ctx)  # kural dışarıda değil, domain'de
    now = clock.now_iso()
    service.status = target.value
    service.updated_at = now
    checkpoint("transition.before_audit")
    db.add(
        StatusHistory(
            service_id=service.id,
            from_status=old,
            to_status=target.value,
            actor_user_id=actor.id,
            note=note,
            at=now,
        )
    )


def _staff_transition(
    factory: Factory, actor: User, tracking_no: str, target: Status, note: str | None = None
) -> None:
    with write_transaction(factory) as db:
        require_staff(actor)
        service = find_service(db, tracking_no)
        _record_status(db, actor, service, target, TransitionContext(actor.role), note)


# --------------------------------------------------------------------------- kayıt oluşturma
def _find_or_create_customer(db: Session, customer: NewCustomer) -> tuple[Customer, str | None]:
    """Mevcut e-postayı yeniden kullanır; yoksa hesap + geçici parola üretir."""
    email = _required(customer.email, "E-posta").lower()
    if not _EMAIL.fullmatch(email):
        raise ValidationError("E-posta geçerli biçimde olmalı.")
    existing = db.scalars(select(Customer).where(func.lower(Customer.email) == email)).first()
    if existing is not None:
        return existing, None

    first = _required(customer.first_name, "Ad")
    last = _required(customer.last_name, "Soyad")
    phone = _required(customer.phone, "Telefon")
    if not _PHONE.fullmatch(phone) or not any(ch in "0123456789" for ch in phone):
        raise ValidationError("Telefon geçerli biçimde olmalı ve en az bir rakam içermelidir.")
    if db.scalars(select(User).where(func.lower(User.email) == email)).first():
        raise ValidationError("Bu e-posta başka bir hesapta kullanılıyor.")

    temp_password = generate_temp_password()
    user = User(
        email=email,
        password_hash=hash_password(temp_password),
        role="CUSTOMER",
        full_name=f"{first} {last}",
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    row = Customer(user_id=user.id, first_name=first, last_name=last, phone=phone, email=email)
    db.add(row)
    db.flush()
    return row, temp_password


def _allocate_tracking_no(db: Session, day: date) -> str:
    """Yazma kilidi (BEGIN IMMEDIATE) altında günün son numarasından devam eder."""
    last = db.scalar(
        select(func.max(ServiceRequest.tracking_no)).where(
            ServiceRequest.tracking_no.like(day_prefix(day) + "%")
        )
    )
    return next_tracking_no(day, last)


def _validated_request_fields(
    device: DeviceInfo, fault_description: str, expected_delivery_date: str
) -> dict[str, str | None]:
    """Cihaz ve arıza alanlarını doğrular; hata varsa hiçbir şey yazılmadan döner."""
    fault = validate_fault_description(fault_description)
    if device.device_type not in DEVICE_TYPES:
        raise ValidationError("Cihaz türü dizüstü veya masaüstü olmalı.")
    try:
        delivery = date.fromisoformat(_required(expected_delivery_date, "Tahmini teslim tarihi"))
    except ValueError as exc:
        raise ValidationError("Tahmini teslim tarihi geçerli olmalı.") from exc
    return {
        "device_type": device.device_type,
        "brand": _required(device.brand, "Marka"),
        "model": _required(device.model, "Model"),
        "serial_no": _required(device.serial_no, "Seri no"),
        "fault_category": validate_fault_category(device.fault_category),
        "fault_description": fault,
        "expected_delivery_date": delivery.isoformat(),
    }


def create_request(
    factory: Factory,
    actor: User,
    customer: NewCustomer,
    device: DeviceInfo,
    fault_description: str,
    expected_delivery_date: str,
) -> RequestCreated:
    """Müşteri (gerekirse) + servis + takip no + ilk durum geçmişi: tek transaction (FR-02/03)."""
    with write_transaction(factory) as db:
        require_staff(actor)
        fields = _validated_request_fields(device, fault_description, expected_delivery_date)
        row, temp_password = _find_or_create_customer(db, customer)
        checkpoint("create_request.after_customer")
        now = clock.now_iso()
        service = ServiceRequest(
            tracking_no=_allocate_tracking_no(db, clock.today()),
            customer_id=row.id,
            status=Status.RECEIVED.value,
            created_at=now,
            updated_at=now,
            **fields,
        )
        db.add(service)
        db.flush()
        db.add(
            StatusHistory(
                service_id=service.id,
                from_status=None,
                to_status=Status.RECEIVED.value,
                actor_user_id=actor.id,
                note="Servis kaydı oluşturuldu",
                at=now,
            )
        )
        return RequestCreated(service.tracking_no, temp_password is not None, temp_password)


# --------------------------------------------------------------------------- teşhis ve teklif
def start_diagnosis(factory: Factory, actor: User, tracking_no: str) -> None:
    _staff_transition(factory, actor, tracking_no, Status.DIAGNOSING)


def _priced_products(db: Session, lines: list[tuple[str, int]]) -> list[tuple[Product, int]]:
    found = []
    for code, qty in lines:
        if not (code or "").strip():
            raise ValidationError("Ürün kodu zorunludur.")
        product = db.scalars(
            select(Product).where(Product.code == code, Product.is_active.is_(True))
        ).first()
        if product is None:
            raise ValidationError(f"Ürün bulunamadı: {code}")
        found.append((product, qty))
    return found


def _supersede_current_quotes(db: Session, service: ServiceRequest) -> None:
    for old in db.scalars(
        select(Quote).where(Quote.service_id == service.id, Quote.is_current.is_(True))
    ):
        old.is_current = False
        if old.status == "PENDING":
            old.status = "SUPERSEDED"


def create_quote(
    factory: Factory,
    actor: User,
    tracking_no: str,
    lines: list[tuple[str, int]],
    labor_kurus: int,
    discount_bp: int,
    submit: bool = False,
) -> QuoteTotals:
    """Teklifi kaydeder (kayıtlı birim fiyatla); submit=True ise müşteri onayına da gönderir."""
    with write_transaction(factory) as db:
        require_staff(actor)
        service = find_service(db, tracking_no)
        assert_quote_allowed(service.status)
        products = _priced_products(db, lines)
        totals = calculate_quote(  # hatalıysa hiçbir şey yazılmaz
            [PricedLine(p.price_kurus, qty) for p, qty in products], labor_kurus, discount_bp
        )
        _supersede_current_quotes(db, service)
        quote = Quote(
            service_id=service.id,
            labor_kurus=totals.labor_kurus,
            discount_bp=totals.discount_bp,
            subtotal_kurus=totals.subtotal_kurus,
            final_kurus=totals.final_kurus,
            status="PENDING",
            is_current=True,
            created_by=actor.id,
            created_at=clock.now_iso(),
        )
        db.add(quote)
        db.flush()
        for product, qty in products:
            db.add(
                QuoteLine(
                    quote_id=quote.id,
                    product_id=product.id,
                    qty=qty,
                    unit_price_kurus=product.price_kurus,
                )
            )
        if submit:
            _submit(db, actor, service)
        return totals


def _submit(db: Session, actor: User, service: ServiceRequest) -> None:
    ctx = TransitionContext(actor.role, has_valid_quote=_current_quote(db, service) is not None)
    _record_status(
        db, actor, service, Status.AWAITING_APPROVAL, ctx, "Teklif müşteri onayına gönderildi"
    )


def submit_for_approval(factory: Factory, actor: User, tracking_no: str) -> None:
    with write_transaction(factory) as db:
        require_staff(actor)
        _submit(db, actor, find_service(db, tracking_no))


def customer_approve(factory: Factory, actor: User, tracking_no: str) -> None:
    """Müşteri yalnız kendi kaydının güncel teklifini onaylar; tutar onayla birlikte kesinleşir."""
    with write_transaction(factory) as db:
        service = find_service(db, tracking_no)
        if not customer_owns(db, actor, service):
            raise ForbiddenError("Bu kayıt size ait değil.")
        quote = _current_quote(db, service)
        ctx = TransitionContext(actor.role, customer_owns_current_quote=quote is not None)
        _record_status(
            db, actor, service, Status.APPROVED, ctx, "Teklif müşteri tarafından onaylandı"
        )
        now = clock.now_iso()
        quote.status, quote.decided_at, quote.decided_by = "APPROVED", now, actor.id
        service.final_amount_kurus = quote.final_kurus


MAX_REJECT_REASON = 500
CUSTOMER_REJECTED = "Müşteri reddetti"


def customer_reject(
    factory: Factory, actor: User, tracking_no: str, reason: str | None = None
) -> None:
    """Müşteri yalnız kendi kaydının güncel teklifini reddeder (ADR-10).

    AWAITING_APPROVAL -> RETURNED_UNREPAIRED. Gerekçe opsiyonel (en çok 500 karakter); "Müşteri
    reddetti" kaydı otomatik yazılır. Nihai tutar kesinleşmez, bu yüzden gelir 0 kalır.
    """
    text = (reason or "").strip()
    if len(text) > MAX_REJECT_REASON:
        raise ValidationError(f"Gerekçe en fazla {MAX_REJECT_REASON} karakter olabilir.")
    with write_transaction(factory) as db:
        service = find_service(db, tracking_no)
        if not customer_owns(db, actor, service):
            raise ForbiddenError("Bu kayıt size ait değil.")
        quote = _current_quote(db, service)
        ctx = TransitionContext(actor.role, customer_owns_current_quote=quote is not None)
        recorded = f"{CUSTOMER_REJECTED}: {text}" if text else CUSTOMER_REJECTED
        _record_status(db, actor, service, Status.RETURNED_UNREPAIRED, ctx, recorded)
        quote.status, quote.decided_at, quote.decided_by = "REJECTED", clock.now_iso(), actor.id
        service.return_reason = recorded
        service.completed_at = service.updated_at


# --------------------------------------------------------------------------- tamir, parça, ödeme
def start_repair(factory: Factory, actor: User, tracking_no: str) -> None:
    _staff_transition(factory, actor, tracking_no, Status.IN_REPAIR)


def use_part(factory: Factory, actor: User, tracking_no: str, product_code: str, qty: int) -> int:
    """Stok düşümü + servis parça kaydı tek transaction; yeni stok miktarını döner."""
    with write_transaction(factory) as db:
        require_staff(actor)
        service = find_service(db, tracking_no)
        assert_parts_allowed(service.status)
        product = db.scalars(
            select(Product).where(Product.code == product_code, Product.is_active.is_(True))
        ).first()
        if product is None:
            raise ValidationError(f"Ürün bulunamadı: {product_code}")
        checkpoint("use_part.loaded")  # test kancası: stok okundu, henüz yazılmadı
        product.stock = deduct(product.stock, qty)  # kilit altında okunmuş stok; yetersizse hata
        db.flush()
        checkpoint("use_part.after_stock")
        db.add(
            ServicePart(
                service_id=service.id,
                product_id=product.id,
                qty=qty,
                unit_price_kurus=product.price_kurus,
                used_at=clock.now_iso(),
                used_by=actor.id,
            )
        )
        return product.stock


def record_payment(factory: Factory, actor: User, tracking_no: str, amount_kurus: int) -> None:
    with write_transaction(factory) as db:
        require_staff(actor)
        service = find_service(db, tracking_no)
        validate_payment(
            amount_kurus, service.final_amount_kurus or 0, _paid(db, service), service.status
        )
        db.add(
            Payment(
                service_id=service.id,
                amount_kurus=amount_kurus,
                paid_at=clock.now_iso(),
                recorded_by=actor.id,
            )
        )


def mark_ready(factory: Factory, actor: User, tracking_no: str) -> None:
    _staff_transition(factory, actor, tracking_no, Status.READY, "Tamir tamamlandı")


def deliver(factory: Factory, actor: User, tracking_no: str) -> None:
    with write_transaction(factory) as db:
        require_staff(actor)
        service = find_service(db, tracking_no)
        ctx = TransitionContext(
            actor.role,
            final_amount_kurus=service.final_amount_kurus,  # None korunur: 0 sayılmaz
            paid_kurus=_paid(db, service),
        )
        _record_status(db, actor, service, Status.DELIVERED, ctx, "Teslim edildi")
        service.completed_at = service.updated_at


def return_unrepaired(factory: Factory, actor: User, tracking_no: str, reason: str) -> None:
    """Personelin kayıtlı iade kararı; gerekçe zorunlu (BR-05). Müşteri reddi: customer_reject."""
    with write_transaction(factory) as db:
        require_staff(actor)
        service = find_service(db, tracking_no)
        ctx = TransitionContext(actor.role, return_reason=reason)
        _record_status(db, actor, service, Status.RETURNED_UNREPAIRED, ctx, (reason or "").strip())
        service.return_reason = reason.strip()
        service.completed_at = service.updated_at


# --------------------------------------------------------------------------- atama (FR-04)
def assign_technician(
    factory: Factory, actor: User, tracking_no: str, technician_email: str
) -> None:
    """Yönetici açık servise mevcut ve aktif bir teknisyen atar; atama denetim kaydına yazılır.

    Atama bilgi amaçlıdır (ADR-11): teknisyenin işlem yetkisini değiştirmez. Denetim satırı
    durum değiştirmez; eski ve yeni durum aynıdır, not eski → yeni teknisyeni taşır.
    """
    with write_transaction(factory) as db:
        require_admin(actor)
        service = find_service(db, tracking_no)
        assert_editable(service.status)  # kapalı kayıtta atama değişmez (BR-09)
        email = (technician_email or "").strip().lower()
        technician = db.scalars(
            select(User).where(
                func.lower(User.email) == email, User.role == "TECHNICIAN", User.is_active.is_(True)
            )
        ).first()
        if technician is None:
            raise ValidationError("Atanabilecek aktif bir teknisyen seçin.")
        if service.assigned_technician_id == technician.id:
            raise ValidationError("Servis zaten bu teknisyene atanmış.")
        previous = (
            db.get(User, service.assigned_technician_id) if service.assigned_technician_id else None
        )
        before = previous.full_name if previous else "atanmamış"
        now = clock.now_iso()
        service.assigned_technician_id = technician.id
        service.updated_at = now
        checkpoint("assign.before_audit")
        db.add(
            StatusHistory(
                service_id=service.id,
                from_status=service.status,
                to_status=service.status,
                actor_user_id=actor.id,
                at=now,
                note=f"Atama: {before} → {technician.full_name}",
            )
        )
