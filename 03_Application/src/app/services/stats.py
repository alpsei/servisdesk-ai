"""Yönetici istatistikleri (FR-18, BR-16) ve geçmiş servis analizi (FR-16, ADR-17)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.faults import validate_fault_category
from app.domain.history_stats import HistoryRecord, HistoryStats, analyze_history
from app.domain.reports import RevenueReport, ServiceFinancial, revenue_report
from app.models import Product, ServiceRequest, User
from app.services.permissions import require_admin, require_staff


@dataclass(frozen=True)
class AdminStats:
    status_counts: dict[str, int]
    revenue: RevenueReport
    product_count: int
    stock_units: int
    out_of_stock: int


def admin_stats(db: Session, actor: User) -> AdminStats:
    """Salt okunur. Kayıt yoksa sıfırlar döner; gelir yalnız DELIVERED servislerden gelir."""
    require_admin(actor)
    counts = {
        status: int(total)
        for status, total in db.execute(
            select(ServiceRequest.status, func.count()).group_by(ServiceRequest.status)
        )
    }
    financials = [
        ServiceFinancial(status, final)
        for status, final in db.execute(
            select(ServiceRequest.status, ServiceRequest.final_amount_kurus)
        )
    ]
    products = db.execute(
        select(
            func.count(Product.id),
            func.coalesce(func.sum(Product.stock), 0),
            func.coalesce(func.sum(Product.stock == 0), 0),
        ).where(Product.is_active.is_(True))
    ).one()
    return AdminStats(
        counts, revenue_report(financials), int(products[0]), int(products[1]), int(products[2])
    )


@dataclass(frozen=True)
class HistoryAnalysis:
    category: str | None
    device_type: str | None
    stats: HistoryStats


def _duration_days(created_at: str, completed_at: str | None) -> int | None:
    if not completed_at:
        return None
    return (date.fromisoformat(completed_at[:10]) - date.fromisoformat(created_at[:10])).days


def analyze_similar_faults(
    db: Session, actor: User, category: str, device_type: str = ""
) -> HistoryAnalysis:
    """Benzer = aynı fault_category (+ verilmişse device_type). Yalnız tamamlanmış kayıtlar ve
    yalnız anonim alanlar (takip no, ücret, tarih) okunur; müşteri verisi sorguya girmez.
    """
    require_staff(actor)
    valid = validate_fault_category(category)
    if valid is None:
        return HistoryAnalysis(None, None, analyze_history([]))
    stmt = select(
        ServiceRequest.tracking_no,
        ServiceRequest.status,
        ServiceRequest.final_amount_kurus,
        ServiceRequest.created_at,
        ServiceRequest.completed_at,
    ).where(ServiceRequest.fault_category == valid, ServiceRequest.status == "DELIVERED")
    device = device_type if device_type in ("laptop", "desktop") else None
    if device:
        stmt = stmt.where(ServiceRequest.device_type == device)
    rows = db.execute(stmt.order_by(ServiceRequest.id)).all()
    records = [
        HistoryRecord(no, status, final, _duration_days(created, completed))
        for no, status, final, created, completed in rows
    ]
    return HistoryAnalysis(valid, device, analyze_history(records))
