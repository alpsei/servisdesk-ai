"""CPU uyumluluğu: C1 soket, C2 destek listesi (tam sayılır), C3 BIOS (ARCHITECTURE §5.4)."""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from typing import Any

from app.domain.compat.parsing import compare_bios, is_unknown, norm, parse_bios
from app.domain.compat.results import CompatResult, Findings


def check_cpu(
    device: Mapping[str, Any],
    product: Mapping[str, Any],
    product_key: Hashable,
    support: Mapping[Hashable, str | None],
) -> CompatResult:
    """`support`: bu cihaz için destek listesi {ürün anahtarı: en düşük BIOS veya None}.

    Boş `support` = cihaz için hiç satır yok (liste bilinmiyor → eksik).
    """
    f = Findings()
    socket = device.get("cpu_socket")
    if not is_unknown(socket) and norm(socket) == "yok":
        f.conflict("CPU_NOT_UPGRADEABLE", "İşlemci anakarta lehimli; yükseltilemez.")
        return f.result()
    f.require(device, "device", ("cpu_socket",))
    f.require(product, "product", ("cpu_socket",))

    # C1: soket
    if not f.missing and norm(socket) != norm(product["cpu_socket"]):
        f.conflict(
            "CPU_SOCKET_MISMATCH",
            f"{product['cpu_socket']} işlemci, {socket} soketli cihazla uyumsuz.",
        )

    # C2: destek listesi (≥ 1 satır varsa liste tam sayılır)
    if not support:
        f.add_missing("device_cpu_support")
    elif product_key not in support:
        f.conflict("CPU_NOT_IN_SUPPORT_LIST", "İşlemci üretici destek listesinde yok.")
    else:
        _check_bios(f, device, support[product_key])
    return f.result()


def _check_bios(f: Findings, device: Mapping[str, Any], min_bios: str | None) -> None:
    """C3: en düşük BIOS kayıtlı değilse kontrol edilmez, not düşülür."""
    if is_unknown(min_bios):
        f.note("BIOS koşulu kayıtlı değil.")
        return
    required = parse_bios(min_bios)
    if required is None:
        f.add_missing("device_cpu_support.min_bios_version")
        return
    if is_unknown(device.get("bios_version_installed")):
        f.add_missing("device.bios_version_installed")
        return
    installed = parse_bios(device["bios_version_installed"])
    if installed is None:
        f.add_missing("device.bios_version_installed")
    elif compare_bios(installed, required) < 0:
        f.conflict(
            "CPU_BIOS_TOO_OLD",
            f"BIOS güncellemesi gerekir (kurulu {device['bios_version_installed']}, "
            f"en düşük {min_bios}).",
        )
