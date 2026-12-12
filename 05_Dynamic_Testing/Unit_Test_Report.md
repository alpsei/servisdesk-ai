# Birim Test Raporu

**Proje:** Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi
**Hazırlayan:** Alper Serin (Geliştirici + QA)
**Tarih:** 12.12.2026
**Test edilen sürüm:** `main` @ `ff04b64` (v1.1 düzeltmeleri dahil)

## 1. Kapsam

`03_Application/tests/unit/` altındaki testler: saf alan mantığı (fiyat hesabı, uyumluluk motoru, durum makinesi, doğrulama, guard/PII, araçlar). Saf alan katmanı mock'suz test edilir; birkaç dosya (ör. araç betikleri, geçici dosya/veritabanı kullanan testler) bunun dışındadır ve klasör gereği birim sayılmıştır.

## 2. Sonuç

| Ölçüt | Değer |
|---|---|
| Çalıştırılan test | 198 |
| Geçen | 198 |
| Kalan (Fail) | 0 |
| Atlanan / Not Run | 0 |
| Testlerin süre toplamı | 15.4 sn |

Tüm paket: **444 passed in 146.17s (0:02:26)** (444 test, tek koşu, `raw/pytest_verbose.txt`).


## 3. Dosya bazında testler

| Dosya | Test | Süre (sn) | TC kimlikleri |
|---|---|---|---|
| `test_ai_timeout.py` | 2 | 0.0 | TC-U-28 |
| `test_ai_units.py` | 59 | 0.3 | TC-I-11 |
| `test_ascii_digits.py` | 17 | 0.0 | TC-U-04, TC-U-17, TC-U-24, TC-U-26, TC-U-27 |
| `test_compat_cpu_gpu.py` | 2 | 0.0 | TC-U-17, TC-U-18 |
| `test_compat_ram.py` | 5 | 0.0 | TC-U-13, TC-U-14, TC-U-15, TC-U-19 |
| `test_compat_ssd.py` | 1 | 0.0 | TC-U-16 |
| `test_def01_phone.py` | 8 | 3.7 | TC-U-26 |
| `test_def02_local_time.py` | 6 | 0.0 | TC-U-26 |
| `test_guard.py` | 51 | 0.1 | TC-U-24 |
| `test_history_stats.py` | 2 | 0.0 | TC-U-22, TC-U-23 |
| `test_pii.py` | 1 | 0.0 | TC-U-27 |
| `test_planner_filters.py` | 2 | 0.0 | TC-U-20, TC-U-21 |
| `test_pricing.py` | 6 | 0.0 | TC-U-01, TC-U-02, TC-U-03, TC-U-04, TC-U-05, TC-U-06 |
| `test_reports.py` | 1 | 0.0 | TC-U-29 |
| `test_security.py` | 1 | 0.7 | TC-U-25 |
| `test_state_machine.py` | 6 | 0.0 | TC-U-08, TC-U-09, TC-U-10, TC-U-11 |
| `test_stock_sufficiency.py` | 7 | 0.0 | TC-U-21 |
| `test_tracking.py` | 1 | 2.4 | TC-U-26 |
| `test_update_test_docs.py` | 8 | 3.4 | — (yardımcı test) |
| `test_validation_stock.py` | 2 | 0.0 | TC-U-07, TC-U-12 |
| `test_xlsx_to_json.py` | 10 | 4.7 | — (yardımcı test) |

Not: `test_*.py` dosyalarındaki `TC-I-11` işareti bir birim klasöründeki testin entegrasyon senaryosuna bağlandığını gösterir. `— (yardımcı test)` satırları `Test_Cases.xlsx`'te karşılığı olmayan yardımcı testlerdir.

## 4. Komut ve ortam

```
cd 03_Application
NO_PROXY=127.0.0.1,localhost coverage run --branch --source=src/app -m pytest -v -p no:cacheprovider --junitxml=../05_Dynamic_Testing/raw/junit.xml
```
Tüm testler tek koşuda çalıştırılmıştır (birim, entegrasyon ve sistem testleri ayrı ayrı değil, tek `coverage run` ile). Ayrım `tests/` klasör yapısına göre yapılmıştır (`tests/unit`, `tests/integration`, `tests/system`, `tests/nonfunctional`); raporlardaki sayılar `junit.xml` ve `pytest_verbose.txt` kaydından alınmıştır. Test dosyalarındaki `level` işareti her teste konmadığı için ayrım işarete değil klasöre göre yapılmıştır.

| Öğe | Değer |
|---|---|
| İşletim sistemi | Windows 11 (win32) |
| Python | 3.12.10 |
| pytest | 9.2.0 (eklentiler: pytest-cov 7.1.0) |
| coverage | 7.18.0 |
| Commit | `ff04b64` (`origin/main`, PR #12 merge'i), dal `docs/test-raporlari` |
| Tarih | 12.12.2026 |
| Çalıştıran | Alper Serin (yerel makine, sanal ortam `.venv`, `requirements-dev.txt`) |

## 5. Gerçek çıktıdan alıntı (`raw/pytest_verbose.txt`)

```
tests/unit/test_ai_timeout.py::test_fake_llm_59s_returns_and_61s_is_cancelled_at_the_limit_with_timeout PASSED [ 55%]
tests/unit/test_ai_timeout.py::test_default_55s_budget_and_absolute_cap_limit_a_larger_request PASSED [ 55%]
tests/unit/test_ai_units.py::test_invalid_intents_are_rejected_without_leaking_details[{bozuk json] PASSED [ 56%]
tests/unit/test_ai_units.py::test_invalid_intents_are_rejected_without_leaking_details[[]] PASSED [ 56%]
tests/unit/test_ai_units.py::test_invalid_intents_are_rejected_without_leaking_details[null] PASSED [ 56%]
tests/unit/test_ai_units.py::test_invalid_intents_are_rejected_without_leaking_details[raw3] PASSED [ 56%]
...
444 passed in 146.17s (0:02:26)
```

## 6. Kod kapsamı (tüm paket)

Tüm paketin kod kapsamı (`coverage report`, satır+dal): `TOTAL                                3320     91    760     50    96%`. Eşik kontrolü (`tools/check_coverage.py`): **Statement %97.3 (eşik %80), Branch %92.4 (eşik %70) — sağlandı.** Ayrıntı: `Coverage_Report/index.html`, `Coverage_Report/coverage.txt`. Kapsam birim/entegrasyon/sistem için ayrı ayrı ölçülmemiştir; tek koşunun toplamıdır.

## 7. Yorum

- Birim klasöründeki tüm testler geçti; başarısız veya atlanan yok.
- Önemli alanlar: ücret/indirim hesabı (`test_pricing`), durum makinesi (`test_state_machine`), uyumluluk motoru (`test_compat_*`), stok yeterliliği (`test_stock_sufficiency`, CR-01), DEF-01 telefon doğrulaması (`test_def01_phone`), DEF-02 yerel saat (`test_def02_local_time`), AI guard ve PII (`test_guard`, `test_pii`).
- Sayı hedefi (≥ 15 birim testi) aşılmıştır; ancak bu sayı pytest test fonksiyonu/parametre sayısıdır, `Test_Cases.xlsx`'teki TC sayısı ile aynı değildir.
- Bu rapor yalnızca bu koşunun sonucunu bildirir; sonuç uydurulmamıştır.
