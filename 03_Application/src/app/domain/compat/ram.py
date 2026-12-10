"""RAM uyumluluğu: kurallar R0–R5 (ARCHITECTURE §5.4)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.domain.compat.parsing import as_list, norm, to_number
from app.domain.compat.results import CompatResult, Findings

DEVICE_TEXT = ("ram_generation", "ram_form_factor")
DEVICE_NUMBERS = (
    "ram_slots_total",
    "ram_soldered_gb",
    "ram_max_gb",
    "cfg_ram_installed_gb",
    "cfg_ram_slots_free",
)
PRODUCT_TEXT = ("ram_generation", "ram_form_factor")
PRODUCT_NUMBERS = ("module_capacity_gb", "modules_in_pack")


def modules_for(product: Mapping[str, Any], packs: int) -> int | None:
    """Alınacak modül sayısı = paket adedi × paketteki modül (kit = 2)."""
    per_pack = to_number(product.get("modules_in_pack"))
    return int(per_pack) * packs if per_pack is not None else None


def check_ram(
    device: Mapping[str, Any],
    product: Mapping[str, Any],
    packs: int = 1,
    mode: str = "add",
) -> CompatResult:
    """mode="add": takılı modüller korunur; mode="replace": hepsi çıkarılır."""
    if mode not in ("add", "replace"):
        raise ValueError("mode 'add' veya 'replace' olmalı.")
    if packs < 1:
        raise ValueError("packs en az 1 olmalı.")

    f = Findings()
    f.require(device, "device", DEVICE_TEXT, DEVICE_NUMBERS)
    f.require(product, "product", PRODUCT_TEXT, PRODUCT_NUMBERS)

    # R0: yuva var mı? (lehimli bellek yükseltilemez; diğer kurallar anlamsız)
    slots = to_number(device.get("ram_slots_total"))
    if norm(device.get("ram_form_factor", "")) == "soldered" or slots == 0:
        f.conflict("RAM_NOT_UPGRADEABLE", "Cihazda bellek lehimli veya yuvası yok; yükseltilemez.")
        return f.result()

    _check_type_and_form(f, device, product)
    _check_capacity_and_slots(f, device, product, packs, mode)
    _note_speed(f, device, product)
    return f.result()


def _check_type_and_form(
    f: Findings, device: Mapping[str, Any], product: Mapping[str, Any]
) -> None:
    """R1 nesil ve R2 fiziksel biçim."""
    for key, code, label in (
        ("ram_generation", "RAM_TYPE_MISMATCH", "ram_generation"),
        ("ram_form_factor", "RAM_FORM_MISMATCH", "ram_form_factor"),
    ):
        if _missing(f, "device", (key,)) or _missing(f, "product", (key,)):
            continue
        if norm(device[key]) != norm(product[key]):
            f.conflict(code, f"{product[key]} modül, {device[key]} cihazla uyumsuz ({label}).")


def _check_capacity_and_slots(
    f: Findings, device: Mapping[str, Any], product: Mapping[str, Any], packs: int, mode: str
) -> None:
    """R3 toplam bellek (ram_max_gb lehimli dahil) ve R4 yuva sayısı."""
    modules = modules_for(product, packs)
    capacity = to_number(product.get("module_capacity_gb"))
    needed = ("ram_soldered_gb", "ram_max_gb", "cfg_ram_installed_gb")
    if modules is not None and capacity is not None and not _missing(f, "device", needed):
        kept = to_number(device["cfg_ram_installed_gb"]) if mode == "add" else 0
        total = to_number(device["ram_soldered_gb"]) + kept + modules * capacity
        maximum = to_number(device["ram_max_gb"])
        if total > maximum:
            f.conflict(
                "RAM_TOTAL_EXCEEDS_MAX",
                f"Toplam bellek {total} GB olur; cihaz sınırı {maximum} GB.",
            )
    slot_key = "cfg_ram_slots_free" if mode == "add" else "ram_slots_total"
    if modules is not None and not _missing(f, "device", (slot_key,)):
        available = to_number(device[slot_key])
        if modules > available:
            f.conflict(
                "RAM_SLOTS_INSUFFICIENT",
                f"{modules} modül gerekir; kullanılabilir yuva {available}.",
            )


def _note_speed(f: Findings, device: Mapping[str, Any], product: Mapping[str, Any]) -> None:
    """R5 (ops.): hız çelişki değil, yalnız not."""
    speeds = as_list(device.get("ram_speeds_mts"))
    speed = to_number(product.get("speed_mts"))
    if speeds and speed is not None and str(int(speed)) not in speeds:
        f.note("Modül hızı cihazın belgelenmiş profilinin dışında; desteklenen hızda çalışabilir.")


def _missing(f: Findings, owner: str, keys: tuple[str, ...]) -> bool:
    return any(f"{owner}.{key}" in f.missing for key in keys)
