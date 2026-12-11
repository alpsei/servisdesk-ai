"""Kategoriye göre uyumluluk kuralını çağıran tek giriş noktası."""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from typing import Any

from app.domain.compat.cpu import check_cpu
from app.domain.compat.gpu import check_gpu
from app.domain.compat.ram import check_ram
from app.domain.compat.results import CompatResult, Verdict
from app.domain.compat.ssd import check_ssd

CATEGORIES = ("RAM", "SSD", "CPU", "GPU", "OTHER")


def check_compatibility(
    category: str,
    device: Mapping[str, Any] | None,
    product: Mapping[str, Any],
    *,
    product_key: Hashable | None = None,
    support: Mapping[Hashable, str | None] | None = None,
    packs: int = 1,
    mode: str = "add",
) -> CompatResult:
    """`device` None ise cihaz bilinmiyor: karar BELİRSİZ ("cihaz modelini seçin")."""
    if category not in CATEGORIES:
        raise ValueError(f"Bilinmeyen kategori: {category}")
    if device is None:
        return CompatResult(
            Verdict.UNCERTAIN,
            reasons=("Cihaz modeli bilinmiyor; cihaz modelini seçin.",),
            missing_fields=("device_model",),
        )
    if category == "RAM":
        return check_ram(device, product, packs, mode)
    if category == "SSD":
        return check_ssd(device, product)
    if category == "CPU":
        return check_cpu(device, product, product_key, support or {})
    if category == "GPU":
        return check_gpu(device, product)
    return CompatResult(
        Verdict.UNCERTAIN,
        reasons=("Bu kategori için otomatik uyumluluk kuralı yok.",),
        missing_fields=("compat_rule",),
    )
