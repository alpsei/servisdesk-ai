"""SSD uyumluluğu: S1+S2 protokol/biçim, S3 M.2 anahtarı (ops.), S4 kapasite (ops.)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.domain.compat.parsing import as_list, is_unknown, key_set, norm, parse_pcie_gen, to_number
from app.domain.compat.results import CompatResult, Findings


def _protocols(value: Any) -> set[str]:
    """ "SATA/NVMe" yuvası ikisini de kapsar."""
    return {norm(part) for part in str(value).split("/") if part.strip()}


def _check_slot(slot: Mapping[str, Any], product: Mapping[str, Any]) -> Findings:
    f = Findings()
    forms = as_list(slot.get("form_factors"))
    if is_unknown(slot.get("interface")):
        f.add_missing("device.storage_slots.interface")
    if forms is None:
        f.add_missing("device.storage_slots.form_factors")
    if f.missing:
        return f

    if norm(product["ssd_interface"]) not in _protocols(slot["interface"]):
        f.conflict("SSD_INTERFACE_MISMATCH", f"{product['ssd_interface']} SSD, bu yuvayla uyumsuz.")
    if norm(product["ssd_form_factor"]) not in {norm(item) for item in forms}:
        f.conflict("SSD_FORM_MISMATCH", f"{product['ssd_form_factor']} biçimi bu yuvaya uymuyor.")
    _check_key(f, slot, product)
    _check_capacity(f, slot, product)
    _check_pcie_gen(f, slot, product)
    return f


def _check_key(f: Findings, slot: Mapping[str, Any], product: Mapping[str, Any]) -> None:
    slot_keys, product_keys = key_set(slot.get("m2_key")), key_set(product.get("ssd_m2_key"))
    if slot_keys is None or product_keys is None:
        f.note("M.2 anahtarı doğrulanamadı.")
    elif not slot_keys & product_keys:
        f.conflict("SSD_KEY_MISMATCH", "M.2 anahtarı yuvayla uyuşmuyor.")


def _check_capacity(f: Findings, slot: Mapping[str, Any], product: Mapping[str, Any]) -> None:
    capacity, maximum = to_number(product.get("capacity_gb")), to_number(slot.get("max_gb"))
    if capacity is not None and maximum is not None and capacity > maximum:
        f.conflict("SSD_CAPACITY_EXCEEDS", f"Kapasite {capacity} GB; yuva sınırı {maximum} GB.")


def _check_pcie_gen(f: Findings, slot: Mapping[str, Any], product: Mapping[str, Any]) -> None:
    product_gen, slot_gen = (
        parse_pcie_gen(product.get("ssd_pcie_gen")),
        parse_pcie_gen(slot.get("pcie_gen")),
    )
    if product_gen and slot_gen and product_gen > slot_gen:
        f.note(f"SSD PCIe {product_gen} nesil; yuva PCIe {slot_gen} nesil, hız düşebilir.")


def check_ssd(device: Mapping[str, Any], product: Mapping[str, Any]) -> CompatResult:
    """Cihazın herhangi bir yuvası ürünü kabul ediyorsa uyumludur."""
    top = Findings()
    top.require(product, "product", ("ssd_interface", "ssd_form_factor"))
    slots = device.get("storage_slots")
    if not slots:
        top.add_missing("device.storage_slots")
    if top.missing:
        return top.result()

    return _decide([_check_slot(slot, product) for slot in slots])


def _decide(per_slot: list[Findings]) -> CompatResult:
    for f in per_slot:
        if not f.conflicts and not f.missing:  # bu yuva ürünü kabul ediyor
            return f.result()
    # kabul eden yuva yok: bilinmeyen yuva varsa çelişki kesinleşmez
    undecided = [f for f in per_slot if not f.conflicts and f.missing]
    if undecided:
        return undecided[0].result()
    merged = Findings()
    for f in per_slot:
        merged.extend(f)
    return merged.result()
