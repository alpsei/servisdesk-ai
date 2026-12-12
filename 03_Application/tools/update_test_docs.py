"""Gerçek test sonuçlarını (results.json) teslim Excel dosyalarına işler. Uydurma yok.

Kullanım (03_Application/ içinden; önce testler çalıştırılmış olmalı):

    python -m pytest tests            # results.json'u üretir (betik pytest çalıştırmaz)
    python tools/update_test_docs.py
    python tools/update_test_docs.py --version v1.1   # sürüm etiketini elle belirle

Sürüm etiketi: varsayılan olarak results.json satırlarındaki `version` alanıdır; conftest bunu
`git describe --tags --abbrev=0` (en yakın etiket) ile üretir. Etiketli sürümden sonraki bir
dalda bu hâlâ eski etiketi (örn. v1.0) verir; böyle durumda `--version` ile geçersiz kılın.
Başka bir çalışma ağacında (worktree) üretilen sonuç için `--results <yol>/results.json` verin.

Ne yazar:
  * Test_Cases.xlsx  -> 'Yürütme' sayfası: tasarımdaki HER TC için bir satır (Sürüm, Commit SHA,
    Tarih, Gerçek sonuç, Durum, Kanıt, Not). results.json'da kaydı olmayan TC = "Not Run".
    Aynı (Test ID, Sürüm) çiftinin eski satırı değiştirilir; başka sürümlerin satırları korunur.
  * Traceability_Matrix.xlsx -> 'Gereksinimler' ve 'İş Kuralları' sayfalarında sürüme özel
    sütunlar: "<sürüm> sonuç" (iskeletteki v1.0/v1.1 sonuç sütunu) ve "<sürüm> kapsam"; ayrıca
    son çalıştırılan sürümü yansıtan "TC sonuçları" / "Kapsam durumu". Diğer sürümün
    sütunları korunur.
    Yeni 'Sonuç Özeti' sayfası her çalıştırmada yeniden kurulur.
Orijinaller, git'e girmeyen `.local_backups/` klasörüne zaman damgasıyla yedeklenir.

TC durumu (results.json satırlarından): herhangi biri Fail -> Fail; Blocked -> Blocked;
Partial -> Partial; hepsi Pass -> Pass; kaydı yok -> Not Run. Gereksinim kapsamı: bağlı TC'lerin
hepsi Pass -> Tam; hiçbiri koşmadıysa (Not Run) -> Kapsanmamış; aradaki her şey -> Kısmi.
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
from collections import Counter
from copy import copy
from datetime import UTC, datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

APP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = APP_ROOT.parent
DEFAULT_RESULTS = APP_ROOT / "results.json"
DEFAULT_TC = REPO_ROOT / "02_Test_Planning" / "Test_Cases.xlsx"
DEFAULT_MATRIX = REPO_ROOT / "02_Test_Planning" / "Traceability_Matrix.xlsx"
DEFAULT_BACKUP = REPO_ROOT / ".local_backups"

STATUSES = ("Pass", "Fail", "Blocked", "Partial", "Not Run")
KNOWN_OUTCOMES = frozenset(STATUSES)
SUMMARY_SHEET = "Sonuç Özeti"
EXEC_SHEET = "Yürütme"
EXEC_HEADERS = ("Test ID", "Sürüm", "Commit SHA", "Tarih", "Gerçek sonuç", "Durum", "Kanıt")
FILLS = {
    "Pass": "E2F0D9",
    "Fail": "F8CBAD",
    "Blocked": "F8CBAD",
    "Partial": "FFE699",
    "Not Run": "EDEDED",
}
MATRIX_NEW_HEADERS = ("TC sonuçları", "Kapsam durumu")


class ResultsError(SystemExit):
    """Kullanıcıya gösterilecek net hata (çıkış kodu 2)."""

    def __init__(self, message: str) -> None:
        super().__init__(f"HATA: {message}")


# ------------------------------------------------------------------ results.json
def load_results(path: Path) -> list[dict]:
    if not path.exists():
        raise ResultsError(
            f"{path} bulunamadı. Önce pytest çalıştırın (örn. `python -m pytest tests`); "
            "bu betik testleri kendisi çalıştırmaz."
        )
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ResultsError(f"{path} geçerli JSON değil: {exc}") from None
    if not isinstance(rows, list) or not rows:
        raise ResultsError(f"{path} boş. Önce pytest çalıştırın.")
    for row in rows:
        if not isinstance(row, dict) or not row.get("tc_id"):
            raise ResultsError("results.json satırlarında tc_id yok; dosya beklenen biçimde değil.")
        if row.get("outcome") not in KNOWN_OUTCOMES:
            raise ResultsError(f"Bilinmeyen sonuç değeri: {row.get('outcome')!r} ({row['tc_id']}).")
    return rows


def tc_status(outcomes: list[str]) -> str:
    """Bir TC'ye bağlı testlerin sonuçlarından tek durum. Kayıt yoksa Not Run (Pass YAZILMAZ)."""
    if not outcomes:
        return "Not Run"
    for status in ("Fail", "Blocked", "Partial"):
        if status in outcomes:
            return status
    if all(o == "Pass" for o in outcomes):
        return "Pass"
    return "Partial" if "Pass" in outcomes else "Not Run"  # Pass + Not Run karışımı: kısmen koştu


def aggregate(rows: list[dict]) -> dict[str, dict]:
    by_tc: dict[str, list[dict]] = {}
    for row in rows:
        by_tc.setdefault(row["tc_id"], []).append(row)
    out = {}
    for tc_id, items in by_tc.items():
        outcomes = [i["outcome"] for i in items]
        out[tc_id] = {
            "status": tc_status(outcomes),
            "count": len(items),
            "passed": outcomes.count("Pass"),
            "levels": sorted({i["level"] for i in items if i.get("level")}),
            "reasons": sorted({i["partial_reason"] for i in items if i.get("partial_reason")}),
            "nodeids": [i.get("nodeid", "") for i in items],
            "failed": [i.get("nodeid", "") for i in items if i["outcome"] in ("Fail", "Blocked")],
        }
    return out


def run_info(rows: list[dict]) -> dict:
    commits = sorted({r.get("commit") or "unknown" for r in rows})
    stamps = sorted({r.get("timestamp") or "" for r in rows})
    versions = sorted({r.get("version") or "dev" for r in rows})
    return {
        "commit": commits[-1],
        "commits": commits,
        "date": (stamps[-1] or "")[:10],
        "timestamp": stamps[-1],
        "version": versions[-1],
        "entries": len(rows),
    }


def git_head() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
            cwd=REPO_ROOT,
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


# ------------------------------------------------------------------ Excel yardımcıları
def _header_map(ws: Worksheet) -> dict[str, int]:
    return {str(c.value).strip(): c.column for c in ws[1] if c.value is not None}


def _split_ids(value: object) -> list[str]:
    return [part.strip() for part in str(value or "").split(",") if part.strip().startswith("TC-")]


def design_tcs(wb: openpyxl.Workbook) -> list[dict]:
    ws = wb["Tasarım"]
    cols = _header_map(ws)
    rows = []
    for r in range(2, ws.max_row + 1):
        tc_id = ws.cell(row=r, column=cols["Test ID"]).value
        if tc_id:
            automation = ws.cell(row=r, column=cols["Otomasyon (Evet/Hayır)"]).value
            rows.append({"id": str(tc_id).strip(), "automation": str(automation or "").strip()})
    return rows


def _style_like(src, dst) -> None:
    dst.font, dst.fill, dst.border = copy(src.font), copy(src.fill), copy(src.border)
    dst.alignment = copy(src.alignment)


def _wrap(cell) -> None:
    cell.alignment = Alignment(wrap_text=True, vertical="top")


def _paint(cell, status: str) -> None:
    cell.fill = PatternFill("solid", fgColor=FILLS[status])


def _backup(paths: list[Path], backup_dir: Path) -> list[Path]:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    copies = []
    for path in paths:
        target = backup_dir / f"{path.stem}.{stamp}{path.suffix}"
        shutil.copy2(path, target)
        copies.append(target)
    return copies


# ------------------------------------------------------------------ Test_Cases.xlsx
def _result_text(tc: dict, info: dict | None) -> tuple[str, str]:
    """(Gerçek sonuç metni, Durum)."""
    if info is None:
        manual = " (manuel/otomasyonsuz TC)" if tc["automation"] == "Hayır" else ""
        return f"Çalıştırılmadı: results.json'da kaydı yok{manual}", "Not Run"
    status = info["status"]
    if status == "Pass":
        return f"{info['passed']}/{info['count']} test geçti ({', '.join(info['levels'])})", status
    if status == "Partial":
        reason = "; ".join(info["reasons"]) or "TC adımlarının yalnız bir kısmı koştu"
        return f"Kısmi ({info['passed']}/{info['count']} test geçti): {reason}", status
    failed = ", ".join(info["failed"][:3])
    return f"{status}: {len(info['failed'])}/{info['count']} test; {failed}", status


# pylint: disable-next=too-many-locals
def update_test_cases(
    wb: openpyxl.Workbook, results: dict[str, dict], meta: dict
) -> tuple[Counter, list[str]]:
    """'Yürütme' sayfasını yazar. Dönüş: (durum sayıları, tasarımda olmayan TC kimlikleri)."""
    tcs = design_tcs(wb)
    ws = wb[EXEC_SHEET]
    cols = _header_map(ws)
    missing = [h for h in EXEC_HEADERS if h not in cols]
    if missing:
        raise ResultsError(f"'{EXEC_SHEET}' sayfasında beklenen sütunlar yok: {missing}")
    keep = []  # başka sürümlerin satırları korunur
    for r in range(2, ws.max_row + 1):
        values = [ws.cell(row=r, column=c).value for c in range(1, ws.max_column + 1)]
        if any(v is not None for v in values) and values[cols["Sürüm"] - 1] != meta["version"]:
            keep.append(values)
    ws.delete_rows(2, ws.max_row)
    for values in keep:
        ws.append(values)

    env = f"Python {platform.python_version()} (betik) · commit {meta['commit'][:7]}"
    counts: Counter = Counter()
    for tc in tcs:
        text, status = _result_text(tc, results.get(tc["id"]))
        counts[status] += 1
        info = results.get(tc["id"])
        evidence = (
            f"results.json: {info['count']} test; {info['nodeids'][0]}"
            if info
            else "results.json: kayıt yok"
        )
        note = env
        if status == "Partial":
            note += " · PARTIAL: " + ("; ".join(info["reasons"]) or "kısmi koşu")
        row = {
            "Test ID": tc["id"],
            "Sürüm": meta["version"],
            "Commit SHA": meta["commit"][:7],
            "Tarih": meta["date"],
            "Gerçek sonuç": text,
            "Durum": status,
            "Kanıt": evidence[:300],
            "Not": note,
        }
        ws.append([row.get(h) for h in sorted(cols, key=cols.get)])
        for header in row:
            if header in cols:
                _wrap(ws.cell(row=ws.max_row, column=cols[header]))
        _paint(ws.cell(row=ws.max_row, column=cols["Durum"]), status)
    unknown = sorted(set(results) - {t["id"] for t in tcs})
    return counts, unknown


# ------------------------------------------------------------------ Traceability_Matrix.xlsx
def coverage(statuses: list[str]) -> str:
    if statuses and all(s == "Pass" for s in statuses):
        return "Tam"
    if not statuses or all(s == "Not Run" for s in statuses):
        return "Kapsanmamış"
    return "Kısmi"


def _ensure_columns(ws: Worksheet, headers: tuple[str, ...]) -> dict[str, int]:
    cols = _header_map(ws)
    last = max(cols.values())
    template = ws.cell(row=1, column=last)
    for header in headers:
        if header not in cols:
            last += 1
            cell = ws.cell(row=1, column=last, value=header)
            _style_like(template, cell)
            ws.column_dimensions[cell.column_letter].width = 46 if "sonuç" in header else 16
            cols[header] = last
    return cols


def update_matrix_sheet(
    ws: Worksheet,
    status_of: dict[str, str],
    id_header: str,
    desc_header: str,
    version: str | None = None,
) -> list[dict]:
    """Bir izlenebilirlik sayfasını doldurur; her satır için {id, desc, tcs, coverage} döner."""
    cols = _ensure_columns(ws, MATRIX_NEW_HEADERS)
    version_cols = _ensure_columns(ws, (f"{version} sonuç", f"{version} kapsam")) if version else {}
    ids_col = cols["Test ID'leri"]
    rows = []
    for r in range(2, ws.max_row + 1):
        item = ws.cell(row=r, column=cols[id_header]).value
        if not item:
            continue
        tcs = _split_ids(ws.cell(row=r, column=ids_col).value)
        statuses = [status_of.get(t, "Not Run") for t in tcs]
        cover = coverage(statuses)
        ws.cell(
            row=r,
            column=cols["TC sonuçları"],
            value=", ".join(f"{t}: {s}" for t, s in zip(tcs, statuses, strict=True)),
        )
        ws.cell(row=r, column=cols["Kapsam durumu"], value=cover)
        if version:  # sürüme özel sütunlar: başka sürümün sütunlarına dokunulmaz
            ws.cell(
                row=r,
                column=version_cols[f"{version} sonuç"],
                value=", ".join(f"{t}: {s}" for t, s in zip(tcs, statuses, strict=True)),
            )
            ws.cell(row=r, column=version_cols[f"{version} kapsam"], value=cover)
            for header in (f"{version} sonuç", f"{version} kapsam"):
                _wrap(ws.cell(row=r, column=version_cols[header]))
            _paint(
                ws.cell(row=r, column=version_cols[f"{version} kapsam"]),
                {"Tam": "Pass", "Kısmi": "Partial", "Kapsanmamış": "Not Run"}[cover],
            )
        for header in MATRIX_NEW_HEADERS:
            _wrap(ws.cell(row=r, column=cols[header]))
        _paint(
            ws.cell(row=r, column=cols["Kapsam durumu"]),
            {"Tam": "Pass", "Kısmi": "Partial", "Kapsanmamış": "Not Run"}[cover],
        )
        rows.append(
            {
                "id": str(item).strip(),
                "desc": str(ws.cell(row=r, column=cols[desc_header]).value or "").strip(),
                "tcs": tcs,
                "statuses": statuses,
                "coverage": cover,
            }
        )
    return rows


# pylint: disable-next=too-many-locals
def build_summary(
    wb: openpyxl.Workbook,
    counts: Counter,
    reqs: list[dict],
    rules: list[dict],
    meta: dict,
    warnings: list[str],
) -> dict:
    if SUMMARY_SHEET in wb.sheetnames:
        del wb[SUMMARY_SHEET]
    ws = wb.create_sheet(SUMMARY_SHEET)
    bold = Font(bold=True)
    lines: list[tuple] = [
        ("Test sonuç özeti (results.json'dan; elle düzenlenmez)", None),
        ("Kaynak", f"results.json · {meta['entries']} test kaydı"),
        (
            "Commit / sürüm / tarih",
            f"{meta['commit'][:7]} · {meta['version']} · {meta['timestamp']}",
        ),
        ("Betiği çalıştıran Python", platform.python_version()),
        *[("UYARI", w) for w in warnings],
        (None, None),
        ("TEST CASE DURUMU (tasarımdaki tüm TC)", sum(counts.values())),
        *[(status, counts.get(status, 0)) for status in STATUSES],
        (None, None),
    ]
    tally = Counter(r["coverage"] for r in reqs)
    evaluated = sum(1 for r in reqs if any(s != "Not Run" for s in r["statuses"]))
    auto_full = sum(
        1
        for r in reqs
        if (
            auto := [
                s for t, s in zip(r["tcs"], r["statuses"], strict=True) if not t.startswith("TC-A-")
            ]
        )
        and all(s == "Pass" for s in auto)
    )
    lines += [
        (f"GEREKSİNİM KAPSAMI ({len(reqs)} gereksinim)", None),
        ("Tam (bağlı tüm TC Pass)", tally["Tam"]),
        ("Kısmi (en az biri koştu, hepsi Pass değil)", tally["Kısmi"]),
        ("Kapsanmamış (hiçbir bağlı TC koşmadı)", tally["Kapsanmamış"]),
        (f"En az bir tamamlanmış testle değerlendirilen / {len(reqs)}", evaluated),
        ("Yalnız otomatik TC'ler (TC-A manuel UAT hariç) Pass olan", auto_full),
        (None, None),
        ("İŞ KURALI KAPSAMI", f"{len(rules)} kural"),
        *[
            (f"  {name}", sum(1 for r in rules if r["coverage"] == name))
            for name in ("Tam", "Kısmi", "Kapsanmamış")
        ],
        (None, None),
        ("KAPSANMAMIŞ GEREKSİNİMLER", None),
    ]
    uncovered = [r for r in reqs if r["coverage"] == "Kapsanmamış"]
    lines += [(r["id"], r["desc"]) for r in uncovered] or [("(yok)", None)]
    lines += [(None, None), ("KISMİ GEREKSİNİMLER (Pass olmayan TC'ler)", None)]
    for r in reqs:
        if r["coverage"] == "Kısmi":
            pending = ", ".join(
                f"{t}={s}" for t, s in zip(r["tcs"], r["statuses"], strict=True) if s != "Pass"
            )
            lines.append((r["id"], pending))
    for row in lines:
        ws.append(list(row))
    for cell in ws["A"]:
        if (
            cell.value
            and str(cell.value).isupper()
            or str(cell.value or "").startswith("Test sonuç")
        ):
            cell.font = bold
    ws.column_dimensions["A"].width = 52
    ws.column_dimensions["B"].width = 90
    for row in ws.iter_rows():
        for cell in row:
            _wrap(cell)
    return {"tally": tally, "evaluated": evaluated, "uncovered": [r["id"] for r in uncovered]}


# ------------------------------------------------------------------ ana akış
# pylint: disable-next=too-many-locals
def execute(args: argparse.Namespace) -> int:
    rows = load_results(Path(args.results))
    results = aggregate(rows)
    info = run_info(rows)
    if args.version:
        info["version"] = args.version  # conftest'in `git describe` etiketini geçersiz kılar
    warnings = []
    head = git_head()
    if head and info["commit"] != head:
        warnings.append(
            f"results.json commit'i ({info['commit'][:7]}) şu anki HEAD'den ({head[:7]}) farklı: "
            "sonuçlar eski olabilir; pytest'i yeniden çalıştırın."
        )
    if len(info["commits"]) > 1:
        warnings.append(f"results.json birden çok commit içeriyor: {info['commits']}")

    tc_path, matrix_path = Path(args.testcases), Path(args.matrix)
    wb_tc = openpyxl.load_workbook(tc_path)
    wb_mx = openpyxl.load_workbook(matrix_path)
    counts, unknown = update_test_cases(wb_tc, results, info)
    if unknown:
        warnings.append(f"results.json'da olup Test_Cases tasarımında olmayan TC'ler: {unknown}")
    status_of = {tc: data["status"] for tc, data in results.items()}
    reqs = update_matrix_sheet(
        wb_mx["Gereksinimler"], status_of, "Req ID", "Açıklama", info["version"]
    )
    rules = update_matrix_sheet(wb_mx["İş Kuralları"], status_of, "BR ID", "Kural", info["version"])
    summary = build_summary(wb_mx, counts, reqs, rules, info, warnings)

    if args.dry_run:
        print("(--dry-run: dosyalar yazılmadı)")
    else:
        copies = _backup([tc_path, matrix_path], Path(args.backup_dir))
        wb_tc.save(tc_path)
        wb_mx.save(matrix_path)
        print("Yedek: " + ", ".join(str(c) for c in copies))
    print(
        f"Kaynak: results.json ({info['entries']} kayıt, commit {info['commit'][:7]}, "
        f"{info['date']})"
    )
    total = sum(counts.values())
    print(f"Toplam TC: {total} | " + " | ".join(f"{s}: {counts.get(s, 0)}" for s in STATUSES))
    tally = summary["tally"]
    print(
        f"Gereksinim kapsamı ({len(reqs)}): Tam {tally['Tam']} | Kısmi {tally['Kısmi']} | "
        f"Kapsanmamış {tally['Kapsanmamış']} | değerlendirilen {summary['evaluated']}/{len(reqs)}"
    )
    if summary["uncovered"]:
        print("Kapsanmamış: " + ", ".join(summary["uncovered"]))
    for warning in warnings:
        print("UYARI: " + warning)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", maxsplit=1)[0])
    parser.add_argument("--results", default=str(DEFAULT_RESULTS))
    parser.add_argument("--testcases", default=str(DEFAULT_TC))
    parser.add_argument("--matrix", default=str(DEFAULT_MATRIX))
    parser.add_argument("--backup-dir", default=str(DEFAULT_BACKUP))
    parser.add_argument("--version", help="sürüm etiketi (örn. v1.1); verilmezse results.json'dan")
    parser.add_argument("--dry-run", action="store_true", help="dosyaları yazmadan özet göster")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows konsolunda Türkçe karakterler bozulmasın
    return execute(args)


if __name__ == "__main__":
    sys.exit(main())
