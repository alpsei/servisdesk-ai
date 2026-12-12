"""Aday üretimi: uyumluluk + (RAM için) hedef kapasite kombinasyonu + bütçe/stok filtreleri."""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.domain.compat.engine import check_compatibility
from app.domain.compat.filters import ListingStatus, filter_status
from app.domain.compat.parsing import to_number
from app.domain.compat.results import CompatResult, Verdict


class PlanSummary(Enum):
    OK = "OK"
    UNCERTAIN = "UNCERTAIN"
    NO_SUITABLE_PRODUCT = "NO_SUITABLE_PRODUCT"
    NO_PRODUCT_IN_CATALOG = "NO_PRODUCT_IN_CATALOG"


@dataclass(frozen=True)
class CatalogProduct:
    key: Hashable  # id (CPU destek listesi anahtarı)
    code: str  # PRD-01
    category: str
    price_kurus: int  # birim (RAM'de paket) fiyatı
    stock: int  # birim (RAM'de paket) stoku
    specs: Mapping[str, Any]


@dataclass(frozen=True)
class PlanItem:
    code: str
    packs: int
    total_kurus: int
    status: ListingStatus
    compat: CompatResult | None


@dataclass(frozen=True)
class PlanResult:
    summary: PlanSummary
    items: tuple[PlanItem, ...]


def _solve_packs(
    device: Mapping[str, Any], product: Mapping[str, Any], target_gb: int, mode: str
) -> int | None:
    """lehimli + korunan + paket × modül × kapasite = hedef denklemini çözer (tamsayı paket)."""
    soldered = to_number(device.get("ram_soldered_gb"))
    kept = to_number(device.get("cfg_ram_installed_gb")) if mode == "add" else 0
    capacity, per_pack = (
        to_number(product.get("module_capacity_gb")),
        to_number(product.get("modules_in_pack")),
    )
    if None in (soldered, kept, capacity, per_pack) or capacity * per_pack <= 0:
        return None
    remaining = target_gb - soldered - kept
    pack_gb = capacity * per_pack
    if remaining <= 0 or remaining % pack_gb != 0:
        return None
    return int(remaining // pack_gb)


def _verdict_status(compat: CompatResult) -> ListingStatus | None:
    if compat.verdict is Verdict.INCOMPATIBLE:
        return ListingStatus.INCOMPATIBLE
    if compat.verdict is Verdict.UNCERTAIN:
        return ListingStatus.UNCERTAIN
    return None  # uyumlu: filtrelere geçer


def _evaluate(
    category: str,
    device: Mapping[str, Any],
    product: CatalogProduct,
    target_gb: int | None,
    mode: str,
    support: Mapping[Hashable, str | None] | None,
) -> tuple[int, CompatResult, ListingStatus | None]:
    """(paket adedi, uyumluluk sonucu, uyumsuz/belirsiz/kombinasyon yok ise durum)."""
    packs = 1
    solved = None
    if category == "RAM":
        solved = _solve_packs(device, product.specs, target_gb, mode)
        packs = solved or 1
    compat = check_compatibility(
        category,
        device,
        product.specs,
        product_key=product.key,
        support=support,
        packs=packs,
        mode=mode,
    )
    status = _verdict_status(compat)
    if status is None and category == "RAM" and solved is None:
        status = ListingStatus.NO_COMBINATION  # uyumlu modül ama hedefe tam ulaşmıyor
    return packs, compat, status


def _validate_plan_inputs(category: str, target_gb: int | None, budget_kurus: int | None) -> None:
    if budget_kurus is not None and (isinstance(budget_kurus, bool) or budget_kurus < 0):
        raise ValueError("Bütçe negatif olamaz.")
    if category == "RAM" and (not isinstance(target_gb, int) or target_gb < 1):
        raise ValueError("RAM planı için hedef GB pozitif tamsayı olmalı.")


def plan(
    category: str,
    device: Mapping[str, Any] | None,
    products: Sequence[CatalogProduct],
    *,
    target_gb: int | None = None,
    mode: str = "add",
    budget_kurus: int | None = None,
    in_stock_only: bool = False,
    support: Mapping[Hashable, str | None] | None = None,
) -> PlanResult:
    """Önce uyumluluk, sonra bütçe, sonra stok. Boş sonucun her zaman bir özeti vardır."""
    _validate_plan_inputs(category, target_gb, budget_kurus)
    candidates = [p for p in products if p.category == category]
    if not candidates:
        return PlanResult(PlanSummary.NO_PRODUCT_IN_CATALOG, ())
    if device is None:
        return PlanResult(PlanSummary.UNCERTAIN, ())

    items = []
    for product in candidates:
        packs, compat, status = _evaluate(category, device, product, target_gb, mode, support)
        total = packs * product.price_kurus
        if status is None:
            status = filter_status(total, product.stock, packs, budget_kurus, in_stock_only)
        items.append(PlanItem(product.code, packs, total, status, compat))
    items.sort(key=lambda i: (i.status is not ListingStatus.LISTED, i.total_kurus, i.code))
    return PlanResult(_summarize(items), tuple(items))


def _summarize(items: Sequence[PlanItem]) -> PlanSummary:
    statuses = {i.status for i in items}
    if ListingStatus.LISTED in statuses:
        return PlanSummary.OK
    if ListingStatus.UNCERTAIN in statuses:
        return PlanSummary.UNCERTAIN
    return PlanSummary.NO_SUITABLE_PRODUCT
