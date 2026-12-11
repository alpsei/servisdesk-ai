"""Arıza kategorisi sabit sözlüğü (ADR-17): benzer arıza eşleşmesi buna dayanır."""

from __future__ import annotations

from app.domain.errors import ValidationError

FAULT_CATEGORIES = {
    "RAM_BELLEK": "Bellek (RAM)",
    "DEPOLAMA": "Depolama (SSD/HDD)",
    "ISLEMCI_ANAKART": "İşlemci / anakart",
    "EKRAN_KARTI_GOSTERIM": "Ekran kartı / görüntü",
    "GUC_PSU": "Güç / PSU",
    "SOGUTMA": "Soğutma",
    "YAZILIM_OS": "Yazılım / işletim sistemi",
    "DIGER": "Diğer",
}


def validate_fault_category(value: str | None) -> str | None:
    """Boş değer kategorisiz demektir (None); sözlük dışı değer reddedilir."""
    text = (value or "").strip()
    if not text:
        return None
    if text not in FAULT_CATEGORIES:
        raise ValidationError("Arıza kategorisi listedeki değerlerden biri olmalı.")
    return text
