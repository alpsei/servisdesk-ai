"""Excel -> catalog.json dönüştürücüsü (tools/xlsx_to_json.py). Test_Cases.xlsx'te bu araç için
TC yoktur; yeni TC açılmadı, testler `supporting` işaretlidir."""

import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

import openpyxl
import pytest

APP_ROOT = Path(__file__).resolve().parents[2]
TOOL = APP_ROOT / "tools" / "xlsx_to_json.py"
REAL_XLSX = APP_ROOT.parent / "02_Test_Planning" / "Test_Data" / "Teknik_Veri_Toplama.xlsx"
CATALOG_JSON = APP_ROOT / "src" / "app" / "seed_data" / "catalog.json"

spec = importlib.util.spec_from_file_location("xlsx_to_json", TOOL)
tool = importlib.util.module_from_spec(spec)
sys.modules["xlsx_to_json"] = tool
spec.loader.exec_module(tool)

pytestmark = [pytest.mark.supporting("xlsx_to_json için Test_Cases.xlsx'te TC yok")]


@pytest.fixture
def workbook(tmp_path):
    """Gerçek Excel'in geçici kopyası: testler hücreyi bozup kaydeder."""
    path = tmp_path / "veri.xlsx"
    shutil.copy(REAL_XLSX, path)
    wb = openpyxl.load_workbook(path)

    class Editor:
        def __init__(self):
            self.path = path

        def row_of(self, sheet, key, key_col=1):
            for row in wb[sheet].iter_rows(min_row=2):
                if row[key_col - 1].value == key:
                    return row[0].row
            raise AssertionError(f"{sheet}: {key} yok")

        def set(self, sheet, key, column, value, key_col=1):
            ws = wb[sheet]
            header = [c.value for c in ws[1]]
            row = self.row_of(sheet, key, key_col)
            ws.cell(row=row, column=header.index(column) + 1).value = value  # None da yazılır
            return row

        def save(self):
            wb.save(path)
            return path

    return Editor()


def test_real_workbook_converts_without_errors():
    data, report = tool.convert(REAL_XLSX)
    assert report.errors == [] and data is not None
    assert len(data["devices"]) == 10 and len(data["products"]) == 40
    by_category = {}
    for product in data["products"]:
        by_category[product["category"]] = by_category.get(product["category"], 0) + 1
    assert by_category == {"RAM": 14, "SSD": 12, "CPU": 7, "GPU": 7}
    assert [d["code"] for d in data["devices"]] == [f"DEV-{i:02d}" for i in range(1, 11)]


def test_null_is_unknown_and_yok_is_a_known_value():
    data, _ = tool.convert(REAL_XLSX)
    devices = {d["code"]: d["specs"] for d in data["devices"]}
    assert devices["DEV-10"]["ram_soldered_gb"] is None  # NULL -> bilinmiyor
    assert devices["DEV-01"]["storage_slots"][0]["form_factors"] is None
    assert devices["DEV-01"]["cpu_socket"] == "yok"  # dizüstüde soket yok: bilinen değer
    products = {p["code"]: p["specs"] for p in data["products"]}
    assert products["PRD-39"]["power_connectors"] is None
    assert devices["DEV-08"]["psu_pcie_connectors"] == {"8-pin": 2}
    assert products["PRD-36"]["power_connectors"] == {"16-pin": 1}


def test_prices_become_integer_kurus_and_kit_keeps_pack_size():
    data, _ = tool.convert(REAL_XLSX)
    products = {p["code"]: p for p in data["products"]}
    assert products["PRD-01"]["price_kurus"] == 250_000
    assert products["PRD-03"]["price_kurus"] == 250_050  # 2.500,50 TL (AC-10.2 sınır verisi)
    assert all(isinstance(p["price_kurus"], int) for p in products.values())
    assert products["PRD-13"]["specs"]["modules_in_pack"] == 2  # kit: stok ve fiyat paket başına


def test_blank_cell_is_a_warning_not_an_error(workbook):
    row = workbook.set("Cihazlar", "DEV-02", "chipset", None)
    data, report = tool.convert(workbook.save())
    assert report.errors == [] and data is not None
    assert any(w.startswith(f"Cihazlar:{row}: chipset") for w in report.warnings)
    assert next(d for d in data["devices"] if d["code"] == "DEV-02")["specs"]["chipset"] is None


def test_all_errors_are_listed_at_once_with_sheet_and_row(workbook):
    r1 = workbook.set("Urunler", "PRD-01", "price_try", 12.345)  # 3 ondalık
    r2 = workbook.set("Urunler", "PRD-02", "stock_qty", -1)
    r3 = workbook.set("Urunler", "PRD-13", "modules_in_pack", 3)
    r4 = workbook.set("Cihazlar", "DEV-03", "ram_max_gb", "çok")
    r5 = workbook.set("Cihazlar", "DEV-04", "id", "DEV-4")
    r6 = workbook.set("CPU_Destek", "PRD-27", "device_id", "DEV-99", key_col=2)
    data, report = tool.convert(workbook.save())
    assert data is None
    text = "\n".join(report.errors)
    for sheet, row in (
        ("Urunler", r1),
        ("Urunler", r2),
        ("Urunler", r3),
        ("Cihazlar", r4),
        ("Cihazlar", r5),
        ("CPU_Destek", r6),
    ):
        assert f"{sheet}:{row}:" in text
    assert len(report.errors) >= 6  # ilk hatada durmaz


def test_cli_exit_code_one_and_no_file_written_on_error(workbook, tmp_path, capsys):
    workbook.set("Urunler", "PRD-01", "price_try", "ücretsiz")
    out = tmp_path / "out" / "catalog.json"
    assert tool.main(["--xlsx", str(workbook.save()), "--out", str(out)]) == 1
    assert not out.exists()
    assert "HATA" in capsys.readouterr().err


def test_cli_strict_turns_warnings_into_failure(workbook, tmp_path):
    workbook.set("Cihazlar", "DEV-02", "chipset", None)
    path, out = workbook.save(), tmp_path / "catalog.json"
    assert tool.main(["--xlsx", str(path), "--out", str(out)]) == 0 and out.exists()
    out.unlink()
    assert tool.main(["--xlsx", str(path), "--out", str(out), "--strict"]) == 1
    assert not out.exists()


def test_support_row_with_wrong_socket_or_non_cpu_is_rejected(workbook):
    workbook.set("CPU_Destek", "PRD-27", "product_id", "PRD-30", key_col=2)  # AM5 işlemci, LGA1700
    _, report = tool.convert(workbook.save())
    assert any("soket uyuşmuyor" in e for e in report.errors)


def test_checked_in_catalog_json_matches_excel():
    """catalog.json elle değiştirilmemiş ve güncel: Excel'den yeniden üretilen çıktıyla aynı."""
    data, report = tool.convert(REAL_XLSX)
    assert report.errors == []
    assert json.loads(CATALOG_JSON.read_text(encoding="utf-8")) == data


@pytest.mark.xfail(
    strict=True,
    reason="Urunler!PRD-23 notes hücresinde ekip üyesi adları (Alper/Rabia) var; "
    "Excel düzeltilince "
    "bu işaretçi kaldırılmalı (strict: düzelince XPASS = hata verir)",
)
def test_catalog_json_contains_no_personal_data():
    raw = CATALOG_JSON.read_text(encoding="utf-8")
    data = json.loads(raw)
    assert "sorumlu" not in raw and "senaryo" not in raw  # Excel'in ekip/iç kolonları
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", raw), "e-posta adresi var"
    assert not re.search(r"(?<!\d)(?:\+?90|0)?5\d{9}(?!\d)", raw), "telefon numarası var"
    team = ("alper", "rabia", "zeynep", "dilara", "serin", "kayıkcı", "kayikci", "evcil", "bebek")
    words = set(re.findall(r"\w+", raw.lower()))
    assert not words & set(team), f"ekip üyesi adı: {words & set(team)}"
    assert set(data) == {"schema", "devices", "products", "cpu_support"}
