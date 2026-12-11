"""Raporlar: gelir yalnız DELIVERED servislerden; tamirsiz iade geliri 0 (FR-18, BR-16)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.domain.state_machine import Status


@dataclass(frozen=True)
class ServiceFinancial:
    status: str
    final_kurus: int | None  # teslimde kesinleşen nihai tutar


@dataclass(frozen=True)
class RevenueReport:
    revenue_kurus: int = 0
    completed_repairs: int = 0
    returned_unrepaired: int = 0  # ayrı sayılır, gelire katkısı yok


def revenue_report(services: Iterable[ServiceFinancial]) -> RevenueReport:
    revenue = completed = returned = 0
    for service in services:
        if service.status == Status.DELIVERED:
            completed += 1
            revenue += service.final_kurus or 0
        elif service.status == Status.RETURNED_UNREPAIRED:
            returned += 1
    return RevenueReport(revenue, completed, returned)
