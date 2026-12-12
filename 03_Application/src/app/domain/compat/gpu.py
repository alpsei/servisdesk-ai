"""GPU uyumluluğu: G1 yükseltilebilirlik, G2 PCIe, G3 PSU, G4 konnektör, G5 kasa."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.domain.compat.parsing import (
    is_unknown,
    norm,
    parse_connectors,
    parse_pcie_gen,
    to_bool,
    to_number,
)
from app.domain.compat.results import CompatResult, Findings

DEVICE_NUMBERS = ("psu_watt", "case_max_gpu_length_mm")
PRODUCT_NUMBERS = ("card_length_mm", "recommended_psu_w")


def check_gpu(device: Mapping[str, Any], product: Mapping[str, Any]) -> CompatResult:
    f = Findings()

    # G1: yükseltilemeyen cihazda diğer kurallar gösterilmez
    upgradeable = to_bool(device.get("gpu_upgradeable"))
    if upgradeable is False:
        f.conflict("GPU_NOT_UPGRADEABLE", "Cihazın ekran kartı yükseltilemez.")
        return f.result()
    if upgradeable is None:
        f.add_missing("device.gpu_upgradeable")

    f.require(device, "device", ("pcie_x16_gen",), DEVICE_NUMBERS)
    f.require(product, "product", (), PRODUCT_NUMBERS)

    _check_pcie_slot(f, device, product)
    _check_psu(f, device, product)
    _check_connectors(f, device, product)
    _check_length(f, device, product)
    return f.result()


def _check_pcie_slot(f: Findings, device: Mapping[str, Any], product: Mapping[str, Any]) -> None:
    """G2: PCIe yuvası ("yok" = bilinen değer, çelişki)."""
    pcie = device.get("pcie_x16_gen")
    if is_unknown(pcie):
        return
    if norm(pcie) == "yok":
        f.conflict("GPU_NO_PCIE_SLOT", "Cihazda PCIe x16 yuvası yok.")
        return
    device_gen, card_gen = parse_pcie_gen(pcie), parse_pcie_gen(product.get("gpu_pcie"))
    if device_gen is None:
        f.add_missing("device.pcie_x16_gen")
    elif card_gen and card_gen > device_gen:
        f.note(f"Kart PCIe {card_gen}, yuva PCIe {device_gen}; hız düşebilir.")


def _check_psu(f: Findings, device: Mapping[str, Any], product: Mapping[str, Any]) -> None:
    """G3: güç kaynağı kapasitesi."""
    psu, needed = to_number(device.get("psu_watt")), to_number(product.get("recommended_psu_w"))
    if psu is not None and needed is not None and psu < needed:
        f.conflict("GPU_PSU_TOO_SMALL", f"Güç kaynağı {psu} W; önerilen {needed} W.")


def _check_length(f: Findings, device: Mapping[str, Any], product: Mapping[str, Any]) -> None:
    """G5: kasa uzunluğu (eşit kabul)."""
    length, case = (
        to_number(product.get("card_length_mm")),
        to_number(device.get("case_max_gpu_length_mm")),
    )
    if length is not None and case is not None and length > case:
        f.conflict("GPU_TOO_LONG", f"Kart {length} mm; kasa en fazla {case} mm alır.")
    if not is_unknown(product.get("slot_width")):
        f.note("Kasa slot genişliği verisi yok; kart kalınlığı doğrulanamadı.")


def _check_connectors(f: Findings, device: Mapping[str, Any], product: Mapping[str, Any]) -> None:
    """G4: her konnektör türü için cihazda yeterli adet olmalı (adaptör yok sayılır)."""
    available = parse_connectors(device.get("psu_pcie_connectors"))
    required = parse_connectors(product.get("power_connectors"))
    if available is None:
        f.add_missing("device.psu_pcie_connectors")
    if required is None:
        f.add_missing("product.power_connectors")
    if available is None or required is None:
        return
    for kind, count in sorted(required.items()):
        if available.get(kind, 0) < count:
            f.conflict(
                "GPU_CONNECTOR_MISSING",
                f"Kart {count} adet {kind} ister; cihazda {available.get(kind, 0)} var.",
            )
