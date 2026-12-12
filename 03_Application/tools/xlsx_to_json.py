"""Teknik_Veri_Toplama.xlsx -> catalog.json (seed girdisi). ADR-23 sözleşmesi.

Kullanım (03_Application klasöründen):
    python tools/xlsx_to_json.py [--xlsx YOL] [--out YOL] [--strict]

Hücre anlamı (Okuma / Alan_Sozlugu sayfaları):
  * literal ``NULL``  -> JSON ``null``  (bilinmiyor; kritik alansa uyumluluk BELİRSİZ olur)
  * literal ``yok``   -> ``"yok"``       (özellik cihazda/üründe yoktur; bilinen değerdir)
  * boş hücre         -> henüz bakılmadı: HATA değil UYARI (``null`` yazılır, ``--strict`` ile hata)
Hatalı her satır ``sayfa:satır`` ile raporlanır; tüm hatalar tek seferde listelenir.
Hata varsa çıkış kodu 1, JSON yazılmaz.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import openpyxl  # noqa: E402

from app.domain.compat.parsing import parse_bios, parse_connectors  # noqa: E402
from app.domain.errors import ValidationError  # noqa: E402
from app.domain.money import tl_to_kurus  # noqa: E402

DEFAULT_XLSX = ROOT.parent / "02_Test_Planning" / "Test_Data" / "Teknik_Veri_Toplama.xlsx"
DEFAULT_OUT = ROOT / "src" / "app" / "seed_data" / "catalog.json"

EXAMPLE_ID = "ÖRNEK"  # biçim örneği satırı; JSON'a girmez
DEVICE_ID = re.compile(r"DEV-\d{2}")
PRODUCT_ID = re.compile(r"PRD-\d{2}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

DEVICE_TYPES = ("laptop", "desktop")
CATEGORIES = ("RAM", "SSD", "CPU", "GPU")
RAM_GENERATIONS = ("DDR3", "DDR4", "DDR5", "LPDDR4X", "LPDDR5", "LPDDR5X")

# Boş olması karar vermeyen serbest alanlar (uyarı üretmez).
FREE_DEVICE_COLUMNS = {"model_code", "source_url_2", "crosscheck_url", "notes"}
FREE_PRODUCT_COLUMNS = {"notes"}
# Üst düzey alanlar; geri kalan her şey ``specs`` içine girer. Excel'e özgü kolonlar
# (senaryo, sorumlu = ekip üyesi adı, önerilen üretici, dolu_alan ...) JSON'a hiç girmez.
DEVICE_TOP = (
    "device_type",
    "brand",
    "model",
    "model_code",
    "source_url",
    "source_url_2",
    "crosscheck_url",
    "accessed_on",
    "notes",
)
PRODUCT_TOP = ("category", "brand", "model", "part_number", "source_url", "accessed_on", "notes")

DEVICE_INT = (
    "ram_slots_total",
    "ram_soldered_gb",
    "ram_max_gb",
    "psu_watt",
    "case_max_gpu_length_mm",
    "cfg_ram_installed_gb",
    "cfg_ram_slots_free",
)
DEVICE_YOK_INT = {"psu_watt", "case_max_gpu_length_mm"}  # dizüstüde güç kaynağı/kasa yok
DEVICE_TEXT = (
    "ram_generation",
    "ram_form_factor",
    "cpu_socket",
    "chipset",
    "psu_model",
    "case_model",
)
PRODUCT_TEXT = {
    "RAM": ("ram_generation", "ram_form_factor"),
    "SSD": ("ssd_interface", "ssd_form_factor", "ssd_m2_key"),
    "CPU": ("cpu_socket", "cpu_generation"),
    "GPU": ("gpu_pcie",),
}
PRODUCT_INT = {
    "RAM": ("module_capacity_gb", "modules_in_pack", "speed_mts"),
    "SSD": ("capacity_gb",),
    "CPU": ("tdp_w",),
    "GPU": ("recommended_psu_w",),
}
PRODUCT_NUM = {"GPU": ("card_length_mm", "slot_width")}  # 357.6 mm gibi ondalıklar olur
PRODUCT_GEN = {"SSD": ("ssd_pcie_gen",)}  # 3|4|5|yok|NULL
PRODUCT_CONNECTORS = {"GPU": ("power_connectors",)}


class Blank:
    """Boş hücre işaretçisi (None'dan ayrı: bilinmiyor değil, bakılmamış)."""


BLANK = Blank()


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, sheet: str, row: int, message: str) -> None:
        self.errors.append(f"{sheet}:{row}: {message}" if row else f"{sheet}: {message}")

    def warn(self, sheet: str, row: int, message: str) -> None:
        self.warnings.append(f"{sheet}:{row}: {message}" if row else f"{sheet}: {message}")


class Row:
    """Bir veri satırı: hücre okuma + hata/uyarı kaydı (sayfa ve satır numarasıyla)."""

    def __init__(self, sheet: str, number: int, cells: dict[str, Any], report: Report) -> None:
        self.sheet, self.number, self.cells, self.report = sheet, number, cells, report

    def error(self, column: str, message: str) -> None:
        self.report.error(self.sheet, self.number, f"{column}: {message}")

    def warn(self, column: str, message: str) -> None:
        self.report.warn(self.sheet, self.number, f"{column}: {message}")

    def raw(self, column: str) -> Any:
        """Hücre değeri; boş -> BLANK, literal NULL -> None, aksi halde kırpılmış değer."""
        value = self.cells.get(column)
        if isinstance(value, str):
            value = value.strip()
        if value is None or value == "":
            return BLANK
        if isinstance(value, str) and value.upper() == "NULL":
            return None
        return value

    def present(self, column: str, *, free: bool = False) -> Any:
        """Boşsa uyarır (serbest alanlarda uyarmaz) ve None döndürür."""
        value = self.raw(column)
        if value is BLANK:
            if not free:
                self.warn(column, "hücre boş (henüz bakılmadı); null yazıldı")
            return None
        return value

    def text(self, column: str, *, free: bool = False) -> str | None:
        value = self.present(column, free=free)
        return None if value is None else str(value)

    def integer(
        self, column: str, *, free: bool = False, allow_yok: bool = False
    ) -> int | str | None:
        value = self.present(column, free=free)
        if value is None:
            return None
        if allow_yok and isinstance(value, str) and value.lower() == "yok":
            return "yok"
        number = _as_number(value)
        if number is None or number != int(number) or number < 0:
            self.error(column, f"negatif olmayan tamsayı bekleniyordu, bulundu {value!r}")
            return None
        return int(number)

    def measure(self, column: str, *, free: bool = False) -> int | float | None:
        value = self.present(column, free=free)
        if value is None:
            return None
        number = _as_number(value)
        if number is None or number < 0:
            self.error(column, f"negatif olmayan sayı bekleniyordu, bulundu {value!r}")
            return None
        return int(number) if number == int(number) else number

    def keyword_or_int(self, column: str, allowed: tuple[int, ...]) -> int | str | None:
        """PCIe nesli gibi alanlar: izinli tamsayılar, ``yok`` veya NULL."""
        value = self.present(column)
        if value is None:
            return None
        if isinstance(value, str) and value.lower() == "yok":
            return "yok"
        number = _as_number(value)
        if number is None or number != int(number) or int(number) not in allowed:
            self.error(column, f"{allowed} değerlerinden biri veya 'yok' bekleniyordu: {value!r}")
            return None
        return int(number)

    def date_text(self, column: str) -> str | None:
        value = self.present(column)
        if isinstance(value, (datetime, date)):
            value = value.strftime("%Y-%m-%d")
        if value is None:
            return None
        if not DATE.fullmatch(str(value)):
            self.error(column, f"tarih YYYY-AA-GG olmalı, bulundu {value!r}")
            return None
        return str(value)

    def url(self, column: str, *, required: bool) -> str | None:
        value = self.present(column, free=not required)
        if value is None:
            if required:
                self.error(column, "kaynak bağlantısı zorunlu (NULL/boş olamaz)")
            return None
        if not re.fullmatch(r"https?://\S+", str(value)):
            self.error(column, f"geçerli bir http(s) bağlantısı bekleniyordu: {value!r}")
            return None
        return str(value)

    def connectors(self, column: str) -> dict[str, int] | str | None:
        value = self.present(column)
        if value is None:
            return None
        if isinstance(value, str) and value.lower() == "yok":
            return "yok"
        parsed = parse_connectors(value)
        if parsed is None:
            self.error(column, f"konnektör listesi ayrıştırılamadı: {value!r}")
        return parsed

    def semicolon_list(self, column: str, *, numeric: bool = False) -> list[Any] | str | None:
        value = self.present(column, free=False)
        if value is None:
            return None
        if isinstance(value, str) and value.lower() == "yok":
            return "yok"
        parts = [part.strip() for part in str(value).split(";") if part.strip()]
        if not parts:
            self.error(column, f"liste boş: {value!r}")
            return None
        if not numeric:
            return parts
        numbers = [_as_number(part) for part in parts]
        if any(n is None or n != int(n) or n < 0 for n in numbers):
            self.error(column, f"';' ile ayrılmış tamsayılar bekleniyordu: {value!r}")
            return None
        return [int(n) for n in numbers if n is not None]

    def boolean(self, column: str) -> bool | None:
        value = self.present(column)
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        lowered = str(value).lower()
        if lowered in ("true", "evet"):
            return True
        if lowered in ("false", "hayır", "hayir"):
            return False
        self.error(column, f"TRUE/FALSE bekleniyordu: {value!r}")
        return None

    def bios(self, column: str) -> str | None:
        value = self.present(column)
        if value is None:
            return None
        if isinstance(value, str) and value.lower() == "yok":
            return "yok"
        if parse_bios(value) is None:
            self.error(column, f"BIOS sürümü ayrıştırılamadı: {value!r}")
            return None
        return str(value)

    def choice(self, column: str, allowed: tuple[str, ...]) -> str | None:
        value = self.text(column)
        if value is not None and value not in allowed:
            self.error(column, f"{allowed} değerlerinden biri bekleniyordu: {value!r}")
            return None
        return value


def _as_number(value: Any) -> int | float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def _read_sheet(workbook: Any, name: str, report: Report) -> list[Row]:
    if name not in workbook.sheetnames:
        report.error(name, 0, "sayfa bulunamadı")
        return []
    worksheet = workbook[name]
    rows = list(worksheet.iter_rows(values_only=True))
    if not rows:
        report.error(name, 1, "sayfa boş")
        return []
    header = [str(c).strip() if c is not None else "" for c in rows[0]]
    return [
        Row(name, number, dict(zip(header, values, strict=False)), report)
        for number, values in enumerate(rows[1:], start=2)
        if any(v is not None and str(v).strip() != "" for v in values)
    ]


def _device_specs(row: Row, device_type: str | None) -> dict[str, Any]:
    specs: dict[str, Any] = {}
    for column in DEVICE_TEXT:
        specs[column] = row.text(column)
    if specs["ram_generation"] not in (None, *RAM_GENERATIONS):
        row.error("ram_generation", f"{RAM_GENERATIONS} bekleniyordu: {specs['ram_generation']!r}")
    if specs["ram_form_factor"] not in (None, "SO-DIMM", "DIMM", "soldered"):
        row.error(
            "ram_form_factor", f"SO-DIMM|DIMM|soldered bekleniyordu: {specs['ram_form_factor']!r}"
        )
    for column in DEVICE_INT:
        specs[column] = row.integer(column, allow_yok=column in DEVICE_YOK_INT)
    specs["ram_speeds_mts"] = row.semicolon_list("ram_speeds_mts", numeric=True)
    specs["storage_slots"] = _storage_slots(row)
    specs["bios_version_installed"] = row.bios("bios_version_installed")
    specs["gpu_upgradeable"] = row.boolean("gpu_upgradeable")
    specs["pcie_x16_gen"] = row.keyword_or_int("pcie_x16_gen", (3, 4, 5))
    specs["psu_pcie_connectors"] = row.connectors("psu_pcie_connectors")
    total, free = specs["ram_slots_total"], specs["cfg_ram_slots_free"]
    if total is not None and free is not None and free > total:
        row.error("cfg_ram_slots_free", f"boş yuva ({free}) toplam yuvadan ({total}) büyük olamaz")
    if device_type == "desktop" and specs["cpu_socket"] in ("yok", None):
        row.warn("cpu_socket", "masaüstü cihazda soket yok/bilinmiyor; CPU kuralları çalışmaz")
    return specs


def _storage_slots(row: Row) -> list[dict[str, Any]]:
    """storage1_* / storage2_* düz kolonları -> en çok 2 yuvalı liste.

    İkinci yuvanın arayüzü ve biçimi ikisi de NULL ise ikinci yuva yoktur; yuva 1 NULL alan
    içerebilir (bilinmiyor -> motor BELİRSİZ der).
    """
    slots = []
    for index in (1, 2):
        prefix = f"storage{index}_"
        interface = row.text(prefix + "interface")
        form = row.semicolon_list(prefix + "form_factor")
        if index == 2 and interface is None and form is None:
            continue
        if interface is not None and interface not in ("SATA", "NVMe", "SATA/NVMe"):
            row.error(prefix + "interface", f"SATA|NVMe|SATA/NVMe bekleniyordu: {interface!r}")
        slot = {
            "interface": interface,
            "form_factors": form,
            "m2_key": row.text(prefix + "m2_key"),
            "pcie_gen": row.keyword_or_int(prefix + "pcie_gen", (3, 4, 5)),
            "max_gb": row.integer(prefix + "max_gb") if index == 1 else None,
        }
        slots.append(slot)
    return slots


def _convert_devices(rows: list[Row]) -> list[dict[str, Any]]:
    devices, seen = [], set()
    for row in rows:
        code = row.text("id")
        if code == EXAMPLE_ID:
            continue
        if code is None or not DEVICE_ID.fullmatch(code):
            row.error("id", f"DEV-NN biçimi bekleniyordu: {code!r}")
            continue
        if code in seen:
            row.error("id", f"{code} birden çok kez tanımlı")
            continue
        seen.add(code)
        device_type = row.choice("device_type", DEVICE_TYPES)
        entry: dict[str, Any] = {"code": code, "device_type": device_type}
        entry["brand"], entry["model"] = row.text("brand"), row.text("model")
        entry["model_code"] = row.text("model_code", free=True)
        entry["source_url"] = row.url("source_url", required=True)
        entry["source_url_2"] = row.url("source_url_2", required=False)
        entry["crosscheck_url"] = row.url("crosscheck_url", required=False)
        entry["accessed_on"] = row.date_text("accessed_on")
        entry["notes"] = row.text("notes", free=True)
        for key in ("brand", "model"):
            if entry[key] is None:
                row.error(key, "zorunlu alan (NULL/boş olamaz)")
        entry["specs"] = _device_specs(row, device_type)
        devices.append(entry)
    return devices


def _product_specs(row: Row, category: str) -> dict[str, Any]:
    specs: dict[str, Any] = {}
    for column in PRODUCT_TEXT.get(category, ()):
        specs[column] = row.text(column)
    for column in PRODUCT_INT.get(category, ()):
        specs[column] = row.integer(column)
    for column in PRODUCT_NUM.get(category, ()):
        specs[column] = row.measure(column)
    for column in PRODUCT_GEN.get(category, ()):
        specs[column] = row.keyword_or_int(column, (3, 4, 5))
    for column in PRODUCT_CONNECTORS.get(category, ()):
        specs[column] = row.connectors(column)
    if category == "RAM":
        if specs["ram_form_factor"] not in (None, "SO-DIMM", "DIMM"):
            row.error("ram_form_factor", f"SO-DIMM|DIMM bekleniyordu: {specs['ram_form_factor']!r}")
        if specs["ram_generation"] not in (None, *RAM_GENERATIONS):
            row.error(
                "ram_generation", f"{RAM_GENERATIONS} bekleniyordu: {specs['ram_generation']!r}"
            )
        pack = specs["modules_in_pack"]
        if pack is not None and pack not in (1, 2):
            row.error("modules_in_pack", f"1 veya 2 olmalı (kit = 2), bulundu {pack}")
    return specs


def _convert_products(rows: list[Row]) -> list[dict[str, Any]]:
    products, seen = [], set()
    for row in rows:
        code = row.text("id")
        if code == EXAMPLE_ID:
            continue
        if code is None or not PRODUCT_ID.fullmatch(code):
            row.error("id", f"PRD-NN biçimi bekleniyordu: {code!r}")
            continue
        if code in seen:
            row.error("id", f"{code} birden çok kez tanımlı")
            continue
        seen.add(code)
        category = row.choice("category", CATEGORIES)
        entry: dict[str, Any] = {"code": code, "category": category}
        entry["brand"], entry["model"] = row.text("brand"), row.text("model")
        entry["part_number"] = row.text("part_number")
        entry["source_url"] = row.url("source_url", required=True)
        entry["accessed_on"] = row.date_text("accessed_on")
        entry["notes"] = row.text("notes", free=True)
        entry["price_kurus"] = _price(row)
        entry["stock"] = row.integer("stock_qty")
        for key in ("brand", "model"):
            if entry[key] is None:
                row.error(key, "zorunlu alan (NULL/boş olamaz)")
        for key in ("price_kurus", "stock"):
            if (
                entry[key] is None
                and row.raw("price_try" if key == "price_kurus" else "stock_qty") is None
            ):
                row.error(key, "fiyat ve stok NULL olamaz")
        entry["specs"] = _product_specs(row, category) if category else {}
        products.append(entry)
    return products


def _price(row: Row) -> int | None:
    value = row.present("price_try")
    if value is None:
        return None
    try:
        text = format(Decimal(str(value)), "f") if not isinstance(value, str) else value
        return tl_to_kurus(text)
    except (ValidationError, ValueError, ArithmeticError) as exc:
        row.error("price_try", f"TL tutarı (en çok 2 ondalık, ≥ 0) bekleniyordu: {value!r} ({exc})")
        return None


def _convert_support(
    rows: list[Row], devices: list[dict[str, Any]], products: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    device_by_code = {d["code"]: d for d in devices}
    product_by_code = {p["code"]: p for p in products}
    support, seen = [], set()
    for row in rows:
        device_code, product_code = (
            row.text("device_id", free=True),
            row.text("product_id", free=True),
        )
        if device_code == EXAMPLE_ID:
            continue
        if product_code is None and row.raw("min_bios_version") is BLANK:
            continue  # sayfa altındaki açıklama satırı
        if device_code not in device_by_code:
            row.error("device_id", f"bilinmeyen cihaz: {device_code!r}")
            continue
        if product_code not in product_by_code:
            row.error("product_id", f"bilinmeyen ürün: {product_code!r}")
            continue
        product = product_by_code[product_code]
        if product["category"] != "CPU":
            row.error("product_id", f"{product_code} bir CPU değil ({product['category']})")
            continue
        if (device_code, product_code) in seen:
            row.error("product_id", f"({device_code}, {product_code}) çifti yinelendi")
            continue
        seen.add((device_code, product_code))
        socket_d, socket_p = (
            device_by_code[device_code]["specs"].get("cpu_socket"),
            product["specs"].get("cpu_socket"),
        )
        if socket_d and socket_p and socket_d != socket_p:
            row.error("product_id", f"soket uyuşmuyor: cihaz {socket_d}, işlemci {socket_p}")
            continue
        min_bios = row.bios("min_bios_version")
        if min_bios == "yok":
            row.error("min_bios_version", "'yok' anlamsız; sürüm veya NULL yazın")
            min_bios = None
        support.append(
            {
                "device": device_code,
                "product": product_code,
                "min_bios_version": min_bios,
                "source_url": row.url("source_url", required=True),
                "accessed_on": row.date_text("accessed_on"),
                "notes": row.text("notes", free=True),
            }
        )
    return support


def _check_support_completeness(
    devices: list[dict[str, Any]],
    products: list[dict[str, Any]],
    support: list[dict[str, Any]],
    report: Report,
) -> None:
    """C2: listede olmayan işlemci uyumsuz sayılır; liste eksikse doğru ürün haksız elenir."""
    listed = {(s["device"], s["product"]) for s in support}
    for device in devices:
        socket = device["specs"].get("cpu_socket")
        if device["device_type"] != "desktop" or socket in (None, "yok"):
            continue
        rows_for_device = [s for s in support if s["device"] == device["code"]]
        if not rows_for_device:
            report.warn(
                "CPU_Destek",
                0,
                f"{device['code']} için hiç destek satırı yok (CPU kuralı EKSİK sayılır)",
            )
        for product in products:
            if (
                product["category"] == "CPU"
                and product["specs"].get("cpu_socket") == socket
                and (device["code"], product["code"]) not in listed
            ):
                report.warn(
                    "CPU_Destek",
                    0,
                    f"{device['code']} ({socket}) listesinde {product['code']} yok; "
                    "listede yok = uyumsuz sayılacak, üretici listesini kontrol edin",
                )
        for entry in rows_for_device:
            if entry["min_bios_version"] is None:
                report.warn(
                    "CPU_Destek",
                    0,
                    f"({entry['device']}, {entry['product']}) min BIOS NULL: "
                    "BIOS koşulu denetlenmez",
                )


def convert(xlsx_path: Path) -> tuple[dict[str, Any] | None, Report]:
    report = Report()
    workbook = openpyxl.load_workbook(xlsx_path, data_only=True)
    devices = _convert_devices(_read_sheet(workbook, "Cihazlar", report))
    products = _convert_products(_read_sheet(workbook, "Urunler", report))
    support = _convert_support(_read_sheet(workbook, "CPU_Destek", report), devices, products)
    _check_support_completeness(devices, products, support, report)
    if report.errors:
        return None, report
    data = {
        "schema": "catalog/1",
        "devices": devices,
        "products": products,
        "cpu_support": support,
    }
    return data, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Teknik_Veri_Toplama.xlsx -> catalog.json")
    parser.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--strict", action="store_true", help="uyarıları da hata say")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    data, report = convert(args.xlsx)
    for line in report.warnings:
        print(f"UYARI  {line}", file=sys.stderr)
    for line in report.errors:
        print(f"HATA   {line}", file=sys.stderr)
    failed = bool(report.errors) or (args.strict and bool(report.warnings))
    if failed or data is None:
        print(
            f"Başarısız: {len(report.errors)} hata, {len(report.warnings)} uyarı. JSON yazılmadı.",
            file=sys.stderr,
        )
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Yazıldı: {args.out} ({len(data['devices'])} cihaz, {len(data['products'])} ürün, "
        f"{len(data['cpu_support'])} CPU destek satırı; {len(report.warnings)} uyarı)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
