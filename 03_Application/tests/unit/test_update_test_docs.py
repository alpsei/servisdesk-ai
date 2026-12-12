"""tools/update_test_docs.py: results.json -> Excel. Test_Cases.xlsx'te bu araç için TC yoktur;
yeni TC açılmadı (TC işaretçisi ilgisiz bir TC'nin results.json kaydını bozardı), testler
`supporting` işaretlidir."""

import importlib.util
import json
import sys
from pathlib import Path

import openpyxl
import pytest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "update_test_docs.py"
spec = importlib.util.spec_from_file_location("update_test_docs", TOOL)
tool = importlib.util.module_from_spec(spec)
sys.modules["update_test_docs"] = tool
spec.loader.exec_module(tool)

pytestmark = [pytest.mark.supporting("update_test_docs için Test_Cases.xlsx'te TC yok")]

DESIGN_HEADERS = ["Test ID", "Req ID", "Otomasyon (Evet/Hayır)"]
EXEC_HEADERS = [
    "Test ID",
    "Sürüm",
    "Commit SHA",
    "Tarih",
    "Gerçek sonuç",
    "Durum",
    "Kanıt",
    "Bug ID",
    "Not",
]
REQ_HEADERS = ["Req ID", "Açıklama", "Test ID'leri", "v1.0 sonuç"]
BR_HEADERS = ["BR ID", "Kural", "Test ID'leri", "v1.0 sonuç"]
TCS = [
    ("TC-U-01", "Evet"),
    ("TC-U-02", "Evet"),
    ("TC-U-03", "Evet"),
    ("TC-A-01", "Hayır"),
    ("TC-A-02", "Hayır"),
]


def entry(tc, outcome, reason=None, node="t.py::t"):
    return {
        "tc_id": tc,
        "req": [],
        "level": "unit",
        "outcome": outcome,
        "partial_reason": reason,
        "duration_s": 0.1,
        "nodeid": f"{node}_{tc}_{outcome}",
        "commit": "abcdef1234567890",
        "version": "dev",
        "timestamp": "2026-12-11T10:00:00+00:00",
    }


@pytest.fixture
def files(tmp_path):
    tc = openpyxl.Workbook()
    design = tc.active
    design.title = "Tasarım"
    design.append(DESIGN_HEADERS)
    for tc_id, auto in TCS:
        design.append([tc_id, "FR-01", auto])
    execution = tc.create_sheet("Yürütme")
    execution.append(EXEC_HEADERS)
    execution.column_dimensions["E"].width = 40
    tc.create_sheet("Açıklama").append(["dokunulmaz"])
    tc.save(tmp_path / "tc.xlsx")

    mx = openpyxl.Workbook()
    reqs = mx.active
    reqs.title = "Gereksinimler"
    reqs.append(REQ_HEADERS)
    reqs.append(["FR-01", "Tam kapsanan", "TC-U-01", "ÖNCEKİ"])
    reqs.append(["FR-02", "Kısmi kapsanan", "TC-U-01, TC-A-01", None])
    reqs.append(["FR-03", "Hiç koşmayan", "TC-U-03, TC-A-02", None])
    reqs.append(["FR-04", "Kırık", "TC-U-02", None])
    rules = mx.create_sheet("İş Kuralları")
    rules.append(BR_HEADERS)
    rules.append(["BR-01", "kural", "TC-U-03, TC-A-02", None])
    mx.create_sheet("Açıklama").append(["dokunulmaz"])
    mx.save(tmp_path / "mx.xlsx")
    return tmp_path


def write_results(folder, rows):
    path = folder / "results.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    return path


def run_tool(folder, *extra):
    return tool.main(
        [
            "--results", str(folder / "results.json"),
            "--testcases", str(folder / "tc.xlsx"),
            "--matrix", str(folder / "mx.xlsx"),
            "--backup-dir", str(folder / "backup"),
            *extra,
        ]
    )  # fmt: skip


def execution_rows(folder):
    ws = openpyxl.load_workbook(folder / "tc.xlsx")["Yürütme"]
    return {
        r[0]: dict(zip(EXEC_HEADERS, r, strict=True))
        for r in ws.iter_rows(min_row=2, values_only=True)
    }


RESULTS = [
    entry("TC-U-01", "Pass"),
    entry("TC-U-02", "Pass"),
    entry("TC-U-02", "Fail"),  # aynı TC'de bir test kırık: TC Pass olamaz
    entry("TC-A-01", "Partial", "UAT manuel"),
]


def test_only_real_results_are_written_and_missing_tc_stays_not_run(files):
    write_results(files, RESULTS)
    assert run_tool(files) == 0
    rows = execution_rows(files)
    assert set(rows) == {tc for tc, _ in TCS}  # tasarımdaki her TC için satır
    assert rows["TC-U-01"]["Durum"] == "Pass"
    assert rows["TC-U-02"]["Durum"] == "Fail"  # Pass + Fail -> Fail
    assert rows["TC-A-01"]["Durum"] == "Partial" and "UAT manuel" in rows["TC-A-01"]["Not"]
    for missing in ("TC-U-03", "TC-A-02"):  # results.json'da yok: ASLA Pass değil
        assert rows[missing]["Durum"] == "Not Run" and "kaydı yok" in rows[missing]["Gerçek sonuç"]
    assert rows["TC-A-02"]["Gerçek sonuç"].endswith("(manuel/otomasyonsuz TC)")
    assert rows["TC-U-01"]["Commit SHA"] == "abcdef1" and rows["TC-U-01"]["Tarih"] == "2026-12-11"
    assert "Python" in rows["TC-U-01"]["Not"] and rows["TC-U-01"]["Sürüm"] == "dev"


def test_non_pass_results_never_become_pass_in_any_sheet(files):
    write_results(files, [entry(tc, o) for tc, o in (("TC-U-01", "Fail"), ("TC-U-02", "Blocked"))])
    run_tool(files)
    rows = execution_rows(files)
    assert rows["TC-U-01"]["Durum"] == "Fail" and rows["TC-U-02"]["Durum"] == "Blocked"
    assert [r["Durum"] for r in rows.values()].count("Pass") == 0
    ws = openpyxl.load_workbook(files / "mx.xlsx")["Gereksinimler"]
    cover = {r[0]: r[5] for r in ws.iter_rows(min_row=2, values_only=True)}
    assert "Tam" not in cover.values()


def test_matrix_coverage_summary_and_existing_columns_untouched(files):
    write_results(files, RESULTS)
    run_tool(files)
    wb = openpyxl.load_workbook(files / "mx.xlsx")
    ws = wb["Gereksinimler"]
    rows = {r[0]: r for r in ws.iter_rows(min_row=2, values_only=True)}
    assert rows["FR-01"][4:6] == ("TC-U-01: Pass", "Tam")
    assert rows["FR-02"][5] == "Kısmi" and rows["FR-02"][4] == "TC-U-01: Pass, TC-A-01: Partial"
    assert rows["FR-03"][5] == "Kapsanmamış"  # iki TC de koşmadı
    assert rows["FR-04"][5] == "Kısmi"  # koştu ama Fail: Tam değil
    assert rows["FR-01"][3] == "ÖNCEKİ"  # mevcut sonuç sütununa dokunulmadı
    assert wb["İş Kuralları"]["E2"].value == "TC-U-03: Not Run, TC-A-02: Not Run"
    assert wb["İş Kuralları"]["F2"].value == "Kapsanmamış"
    assert wb["Açıklama"]["A1"].value == "dokunulmaz"
    text = " ".join(str(c.value) for row in wb["Sonuç Özeti"].iter_rows() for c in row if c.value)
    assert "FR-03" in text and "Hiç koşmayan" in text  # kapsanmamış gereksinim adıyla listelenir
    assert "Tam (bağlı tüm TC Pass)" in text


def test_version_flag_overrides_label_and_writes_version_specific_matrix_columns(files):
    write_results(files, RESULTS)
    run_tool(files, "--version", "v1.1")
    run_tool(files, "--version", "v1.0")  # ikinci sürüm birincinin sütunlarını silmez
    ws = openpyxl.load_workbook(files / "mx.xlsx")["Gereksinimler"]
    head = [c.value for c in ws[1]]
    for col in ("v1.1 sonuç", "v1.1 kapsam", "v1.0 sonuç", "v1.0 kapsam"):
        assert col in head
    row = {h: v for h, v in zip(head, [c.value for c in ws[2]], strict=True)}
    assert row["v1.1 sonuç"] == row["v1.0 sonuç"] == "TC-U-01: Pass"
    assert row["v1.1 kapsam"] == "Tam"
    versions = {
        r[1]
        for r in openpyxl.load_workbook(files / "tc.xlsx")["Yürütme"].iter_rows(
            min_row=2, values_only=True
        )
    }
    assert versions == {"v1.0", "v1.1"}  # etiket results.json'daki değil, --version'dır


def test_rerun_is_idempotent_replaces_same_version_and_keeps_other_versions(files):
    ws = openpyxl.load_workbook(files / "tc.xlsx")
    ws["Yürütme"].append(
        ["TC-U-01", "v1.0", "1111111", "2026-01-01", "eski", "Pass", "-", None, "-"]
    )
    ws.save(files / "tc.xlsx")
    write_results(files, RESULTS)
    run_tool(files)
    first = openpyxl.load_workbook(files / "tc.xlsx")["Yürütme"].max_row
    run_tool(files)
    wb = openpyxl.load_workbook(files / "tc.xlsx")
    assert wb["Yürütme"].max_row == first == 1 + 1 + len(TCS)  # başlık + v1.0 satırı + 5 TC
    assert [c.value for c in wb["Yürütme"][2]][:2] == ["TC-U-01", "v1.0"]  # eski sürüm korundu
    assert wb["Yürütme"].column_dimensions["E"].width == 40  # biçim bozulmadı
    assert "Sonuç Özeti" in openpyxl.load_workbook(files / "mx.xlsx").sheetnames
    assert openpyxl.load_workbook(files / "mx.xlsx").sheetnames.count("Sonuç Özeti") == 1


def test_missing_or_broken_results_file_gives_clear_error_and_changes_nothing(files, capsys):
    before = (files / "tc.xlsx").read_bytes()
    with pytest.raises(SystemExit) as caught:
        run_tool(files)  # results.json yok
    assert "Önce pytest çalıştırın" in str(caught.value)
    (files / "results.json").write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit):
        run_tool(files)
    write_results(files, [entry("TC-U-01", "Harika")])  # bilinmeyen sonuç değeri
    with pytest.raises(SystemExit) as bad:
        run_tool(files)
    assert "Bilinmeyen sonuç" in str(bad.value)
    assert (files / "tc.xlsx").read_bytes() == before and not (files / "backup").exists()


def test_dry_run_writes_nothing_and_normal_run_makes_backups(files, capsys):
    write_results(files, RESULTS)
    before = (files / "tc.xlsx").read_bytes()
    run_tool(files, "--dry-run")
    assert (files / "tc.xlsx").read_bytes() == before and not (files / "backup").exists()
    run_tool(files)
    backups = sorted(p.name for p in (files / "backup").iterdir())
    assert len(backups) == 2 and backups[0].startswith("mx.") and backups[1].startswith("tc.")
    out = capsys.readouterr().out
    assert "Toplam TC: 5" in out and "Pass: 1" in out and "Fail: 1" in out and "Not Run: 2" in out


def test_status_rules_and_unknown_tc_warning(files, capsys):
    assert tool.tc_status([]) == "Not Run"
    assert tool.tc_status(["Pass", "Pass"]) == "Pass"
    assert tool.tc_status(["Pass", "Partial"]) == "Partial"
    assert tool.tc_status(["Pass", "Blocked"]) == "Blocked"
    assert tool.tc_status(["Pass", "Not Run"]) == "Partial"
    assert tool.coverage([]) == "Kapsanmamış" and tool.coverage(["Pass"]) == "Tam"
    write_results(files, [entry("TC-X-99", "Pass")])  # tasarımda olmayan TC
    run_tool(files)
    assert "TC-X-99" in capsys.readouterr().out
    assert execution_rows(files)["TC-U-01"]["Durum"] == "Not Run"
