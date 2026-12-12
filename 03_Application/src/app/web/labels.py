"""Ekranda İngilizce alan adı görünmesin: tek eşleme sözlüğü (teknik alan -> Türkçe etiket)."""

from __future__ import annotations

import re

FIELD_LABELS: dict[str, str] = {
    "bios_version_installed": "Kurulu BIOS sürümü",
    "capacity_gb": "Kapasite (GB)",
    "card_length_mm": "Kart uzunluğu (mm)",
    "case_max_gpu_length_mm": "Kasanın alabildiği en uzun kart (mm)",
    "case_model": "Kasa modeli",
    "cfg_ram_installed_gb": "Takılı RAM (GB)",
    "cfg_ram_slots_free": "Boş RAM yuvası",
    "chipset": "Yonga seti",
    "cpu_generation": "İşlemci nesli",
    "cpu_socket": "İşlemci soketi",
    "gpu_pcie": "Ekran kartı PCIe nesli",
    "gpu_upgradeable": "Ekran kartı değiştirilebilir",
    "module_capacity_gb": "Modül kapasitesi (GB)",
    "modules_in_pack": "Paketteki modül sayısı",
    "pcie_x16_gen": "PCIe x16 yuva nesli",
    "power_connectors": "Güç konnektörleri",
    "psu_model": "Güç kaynağı modeli",
    "psu_pcie_connectors": "Güç kaynağı PCIe konnektörleri",
    "psu_watt": "Güç kaynağı gücü (W)",
    "ram_form_factor": "RAM biçimi",
    "ram_generation": "RAM nesli",
    "ram_max_gb": "En çok RAM (GB)",
    "ram_slots_total": "Toplam RAM yuvası",
    "ram_soldered_gb": "Anakarta lehimli RAM (GB)",
    "ram_speeds_mts": "Desteklenen RAM hızları (MT/s)",
    "recommended_psu_w": "Önerilen güç kaynağı (W)",
    "slot_width": "Yuva genişliği",
    "speed_mts": "Hız (MT/s)",
    "ssd_form_factor": "SSD biçimi",
    "ssd_interface": "SSD arayüzü",
    "ssd_m2_key": "M.2 anahtar tipi",
    "ssd_pcie_gen": "SSD PCIe nesli",
    "storage_slots": "Depolama yuvaları",
    "tdp_w": "Güç tüketimi (W)",
    "interface": "arayüz",
    "form_factors": "biçimler",
    "min_bios_version": "en düşük BIOS sürümü",
}
OWNER_LABELS = {"device": "Cihaz", "product": "Ürün", "device_cpu_support": "Cihaz işlemci desteği"}

_NAME = re.compile(
    r"\b(?:(device_cpu_support|device|product)\.)?([a-z][a-z0-9]*(?:_[a-z0-9]+)*)(?:\.([a-z_]+))?\b"
)


def field_label(name: str) -> str:
    """ "product.modules_in_pack" -> "Ürün: Paketteki modül sayısı"; bilinmeyen ad olduğu gibi."""
    match = _NAME.fullmatch(name.strip())
    if not match:
        return name
    owner, key, sub = match.groups()
    label = FIELD_LABELS.get(key)
    if label is None:
        return name
    if sub:
        label = f"{label} / {FIELD_LABELS.get(sub, sub)}"
    return f"{OWNER_LABELS[owner]}: {label}" if owner else label


def localize(text: str) -> str:
    """Metindeki teknik alan adlarını Türkçe etikete çevirir (yalnız sözlükte olanları)."""

    return _NAME.sub(lambda match: field_label(match.group(0)), text or "")
