"""Uyumlu adaylara uygulanan filtreler: önce bütçe, sonra stok (BR-11, FR-14)."""

from __future__ import annotations

from enum import Enum


class ListingStatus(Enum):
    LISTED = "LISTED"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNCERTAIN = "UNCERTAIN"
    EXCLUDED_BUDGET = "EXCLUDED_BUDGET"
    EXCLUDED_STOCK = "EXCLUDED_STOCK"
    NO_COMBINATION = "NO_COMBINATION"


def within_budget(total_kurus: int, budget_kurus: int | None) -> bool:
    """Bütçe yoksa her tutar uygun; toplam bütçeye EŞİTSE kabul, 1 kuruş fazlaysa red."""
    return budget_kurus is None or total_kurus <= budget_kurus


def has_stock(stock: int, qty: int) -> bool:
    return stock >= qty


def filter_status(
    total_kurus: int,
    stock: int,
    qty: int,
    budget_kurus: int | None = None,
) -> ListingStatus:
    """Yalnız UYUMLU adaylar için çağrılır. Bütçe önce, stok sonra denetlenir.

    Stok yeterliliği (stok >= gereken adet) HER ZAMAN uygunluk koşuludur (AC-10.3); manuel arama,
    AI arama ve test edilen tek kural budur. Kullanıcı "stokta olanlar" demese de yetersiz stoklu
    ürün "Uygun" olamaz."""
    if not within_budget(total_kurus, budget_kurus):
        return ListingStatus.EXCLUDED_BUDGET
    if not has_stock(stock, qty):
        return ListingStatus.EXCLUDED_STOCK
    return ListingStatus.LISTED
