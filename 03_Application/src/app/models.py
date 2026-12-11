"""SQLAlchemy modelleri (şema: 12 tablo + catalog_audit).

Kurallar:
- Para değerleri tamsayı kuruştur (`*_kurus`); float yoktur.
- Tarihler UTC ISO-8601 metni olarak saklanır.
- `specs` JSON alanlarında `null` = bilinmiyor (tahmin yazılmaz).
- Kısıtlar (CHECK/UNIQUE/FK) veritabanında da uygulanır; uygulama koduna güvenilmez.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

ROLES = ("ADMIN", "TECHNICIAN", "CUSTOMER")
DEVICE_TYPES = ("laptop", "desktop")
CATEGORIES = ("RAM", "SSD", "CPU", "GPU", "OTHER")
SERVICE_STATUSES = (
    "RECEIVED",
    "DIAGNOSING",
    "AWAITING_APPROVAL",
    "APPROVED",
    "IN_REPAIR",
    "READY",
    "DELIVERED",
    "RETURNED_UNREPAIRED",
)
QUOTE_STATUSES = ("PENDING", "APPROVED", "REJECTED", "SUPERSEDED")
AI_KINDS = ("SEARCH", "HISTORY")
AI_OUTCOMES = ("OK", "UNCERTAIN", "NO_RESULT", "TIMEOUT", "ERROR", "REFUSED")


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", ROLES), name="ck_users_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True)
    password_hash: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    full_name: Mapped[str] = mapped_column(String)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_last_name", "last_name"),
        Index("ix_customers_phone", "phone"),
        Index("ix_customers_email", "email"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    first_name: Mapped[str] = mapped_column(String)
    last_name: Mapped[str] = mapped_column(String)
    phone: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String)


class DeviceModel(Base):
    __tablename__ = "device_models"
    __table_args__ = (
        CheckConstraint(_in("device_type", DEVICE_TYPES), name="ck_device_models_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String, unique=True)  # DEV-01
    device_type: Mapped[str] = mapped_column(String)
    brand: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    model_code: Mapped[str | None] = mapped_column(String)
    specs: Mapped[dict | None] = mapped_column(JSON)
    source_url: Mapped[str] = mapped_column(String)  # üretici kaynağı zorunlu
    source_url_2: Mapped[str | None] = mapped_column(String)
    crosscheck_url: Mapped[str | None] = mapped_column(String)
    accessed_on: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(Text)
    # Pasife alma: fiziksel silme yok; geçmiş kayıtlar bozulmaz (FR-09/FR-10, ADR-30)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(_in("category", CATEGORIES), name="ck_products_category"),
        CheckConstraint("price_kurus >= 0", name="ck_products_price"),
        CheckConstraint("stock >= 0", name="ck_products_stock"),  # BR-07
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String, unique=True)  # PRD-01
    brand: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    part_number: Mapped[str | None] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)
    price_kurus: Mapped[int] = mapped_column(Integer)
    stock: Mapped[int] = mapped_column(Integer)
    specs: Mapped[dict | None] = mapped_column(JSON)
    source_url: Mapped[str] = mapped_column(String)
    accessed_on: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class DeviceCpuSupport(Base):
    """Anakart üreticisinin CPU destek listesi (cihaz × işlemci)."""

    __tablename__ = "device_cpu_support"

    device_id: Mapped[int] = mapped_column(ForeignKey("device_models.id"), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    min_bios_version: Mapped[str | None] = mapped_column(String)  # NULL = kayıtlı değil
    source_url: Mapped[str] = mapped_column(String)
    accessed_on: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(Text)


class ServiceRequest(Base):
    __tablename__ = "service_requests"
    __table_args__ = (
        CheckConstraint(
            "length(trim(fault_description)) BETWEEN 10 AND 500", name="ck_service_fault_len"
        ),  # BR-01
        CheckConstraint(_in("status", SERVICE_STATUSES), name="ck_service_status"),
        CheckConstraint(
            "final_amount_kurus IS NULL OR final_amount_kurus >= 0", name="ck_service_amount"
        ),
        Index("ix_service_requests_customer_id", "customer_id"),
        Index("ix_service_requests_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tracking_no: Mapped[str] = mapped_column(String, unique=True)  # SRV-YYYYMMDD-NNNNN
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    device_model_id: Mapped[int | None] = mapped_column(ForeignKey("device_models.id"))
    device_type: Mapped[str] = mapped_column(String)
    brand: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    serial_no: Mapped[str | None] = mapped_column(String)
    fault_category: Mapped[str | None] = mapped_column(String)
    fault_description: Mapped[str] = mapped_column(Text)
    expected_delivery_date: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="RECEIVED")
    assigned_technician_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    diagnosis: Mapped[str | None] = mapped_column(Text)
    repair_notes: Mapped[str | None] = mapped_column(Text)
    return_reason: Mapped[str | None] = mapped_column(Text)
    final_amount_kurus: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[str] = mapped_column(String, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(String, default=utc_now_iso)
    completed_at: Mapped[str | None] = mapped_column(String)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)


class Quote(Base):
    __tablename__ = "quotes"
    __table_args__ = (
        CheckConstraint("labor_kurus >= 0", name="ck_quotes_labor"),  # BR-02
        CheckConstraint("discount_bp BETWEEN 0 AND 3000", name="ck_quotes_discount"),  # BR-03
        CheckConstraint("subtotal_kurus >= 0 AND final_kurus >= 0", name="ck_quotes_totals"),
        CheckConstraint(_in("status", QUOTE_STATUSES), name="ck_quotes_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"), index=True)
    labor_kurus: Mapped[int] = mapped_column(Integer)
    discount_bp: Mapped[int] = mapped_column(Integer, default=0)
    subtotal_kurus: Mapped[int] = mapped_column(Integer)
    final_kurus: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String, default="PENDING")
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    decided_at: Mapped[str | None] = mapped_column(String)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[str] = mapped_column(String, default=utc_now_iso)


class QuoteLine(Base):
    __tablename__ = "quote_lines"
    __table_args__ = (
        CheckConstraint("qty > 0", name="ck_quote_lines_qty"),
        CheckConstraint("unit_price_kurus >= 0", name="ck_quote_lines_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("quotes.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    qty: Mapped[int] = mapped_column(Integer)
    unit_price_kurus: Mapped[int] = mapped_column(Integer)  # teklif anındaki kayıtlı fiyat


class ServicePart(Base):
    __tablename__ = "service_parts"
    __table_args__ = (
        CheckConstraint("qty > 0", name="ck_service_parts_qty"),
        CheckConstraint("unit_price_kurus >= 0", name="ck_service_parts_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    qty: Mapped[int] = mapped_column(Integer)
    unit_price_kurus: Mapped[int] = mapped_column(Integer)
    used_at: Mapped[str] = mapped_column(String, default=utc_now_iso)
    used_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount_kurus > 0", name="ck_payments_amount"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"), index=True)
    amount_kurus: Mapped[int] = mapped_column(Integer)
    paid_at: Mapped[str] = mapped_column(String, default=utc_now_iso)
    recorded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class StatusHistory(Base):
    __tablename__ = "status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("service_requests.id"), index=True)
    from_status: Mapped[str | None] = mapped_column(String)
    to_status: Mapped[str] = mapped_column(String)
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(Text)
    at: Mapped[str] = mapped_column(String, default=utc_now_iso)


class AiAuditLog(Base):
    __tablename__ = "ai_audit_log"
    __table_args__ = (
        CheckConstraint(_in("kind", AI_KINDS), name="ck_ai_audit_kind"),
        CheckConstraint(_in("outcome", AI_OUTCOMES), name="ck_ai_audit_outcome"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String)
    query_redacted: Mapped[str] = mapped_column(Text)
    intent_json: Mapped[dict | None] = mapped_column(JSON)
    cited_ids: Mapped[list | None] = mapped_column(JSON)
    outcome: Mapped[str] = mapped_column(String)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    model: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[str] = mapped_column(String, default=utc_now_iso)


class CatalogEvent(Base):
    """Katalog oluşturma/pasife alma denetimi (ADR-30). Fiyat/stok değişimi CatalogAudit'tedir."""

    __tablename__ = "catalog_events"
    __table_args__ = (
        CheckConstraint("entity IN ('PRODUCT', 'DEVICE')", name="ck_events_entity"),
        CheckConstraint(
            "action IN ('CREATE', 'DEACTIVATE', 'REACTIVATE')", name="ck_events_action"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    entity: Mapped[str] = mapped_column(String)
    code: Mapped[str] = mapped_column(String, index=True)
    action: Mapped[str] = mapped_column(String)
    detail: Mapped[dict | None] = mapped_column(JSON)  # oluşturmada girilen alanlar (fiyat kuruş)
    at: Mapped[str] = mapped_column(String, default=utc_now_iso)


class CatalogAudit(Base):
    """Fiyat/stok değişiklik denetimi: kim, hangi ürünün hangi alanını, ne zaman, eski → yeni."""

    __tablename__ = "catalog_audit"
    __table_args__ = (CheckConstraint("field IN ('price_kurus', 'stock')", name="ck_audit_field"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    field: Mapped[str] = mapped_column(String)
    old_value: Mapped[int] = mapped_column(Integer)
    new_value: Mapped[int] = mapped_column(Integer)
    at: Mapped[str] = mapped_column(String, default=utc_now_iso)
