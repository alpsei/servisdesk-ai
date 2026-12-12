# Entegrasyon Test Raporu

**Proje:** Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi
**Hazırlayan:** Alper Serin (Geliştirici + QA)
**Tarih:** 12.12.2026
**Test edilen sürüm:** `main` @ `ff04b64` (v1.1 düzeltmeleri dahil)

## 1. Kapsam

`03_Application/tests/integration/` altındaki testler: servis katmanı + gerçek SQLite veritabanı, katalog arama, tohum veri (seed), AI hattı (sahte/kural tabanlı LLM istemcisi, ağ yok), kullanıcı ilk giriş akışı, istatistikler.

## 2. Sonuç

| Ölçüt | Değer |
|---|---|
| Çalıştırılan test | 128 |
| Geçen | 128 |
| Kalan (Fail) | 0 |
| Atlanan / Not Run | 0 |
| Testlerin süre toplamı | 9.6 sn |

Tüm paket: **444 passed in 146.17s (0:02:26)** (444 test, tek koşu, `raw/pytest_verbose.txt`).


## 3. Dosya bazında testler

| Dosya | Test | Süre (sn) | TC kimlikleri |
|---|---|---|---|
| `test_ai_budget.py` | 9 | 1.0 | TC-I-05 |
| `test_ai_groq.py` | 23 | 0.4 | TC-I-05, TC-I-06, TC-I-08 |
| `test_ai_pipeline.py` | 33 | 0.8 | TC-A-07 |
| `test_ai_tc_full.py` | 6 | 0.4 | TC-I-05, TC-I-06, TC-I-08, TC-I-11 |
| `test_catalog_search.py` | 35 | 0.4 | — (yardımcı test) |
| `test_first_login.py` | 1 | 0.4 | TC-I-02 |
| `test_seed.py` | 13 | 3.4 | — (yardımcı test) |
| `test_service_flow.py` | 6 | 2.5 | TC-I-01, TC-I-03, TC-I-04, TC-I-07, TC-I-10 |
| `test_service_stats.py` | 1 | 0.3 | TC-I-09 |
| `test_stock_sufficiency_db.py` | 1 | 0.0 | TC-S-08 |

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
tests/integration/test_ai_budget.py::test_rules_budget_is_whole_tl_and_converted_to_kurus_by_code[2,5 bin TL'ye 32 GB RAM-2500-250000] PASSED [  0%]
tests/integration/test_ai_budget.py::test_rules_budget_is_whole_tl_and_converted_to_kurus_by_code[2000 lira 32 GB RAM-2000-200000] PASSED [  1%]
tests/integration/test_ai_budget.py::test_llm_and_rules_give_the_same_budget_and_search_result PASSED [  1%]
tests/integration/test_ai_budget.py::test_old_kurus_field_from_llm_is_rejected_and_falls_back_to_correct_rules_budget PASSED [  1%]
tests/integration/test_ai_budget.py::test_schema_tells_llm_the_unit_is_whole_tl_not_kurus PASSED [  2%]
tests/integration/test_ai_groq.py::test_groq_success_uses_json_mode_and_keeps_decision_in_code PASSED [  2%]
...
444 passed in 146.17s (0:02:26)
```

## 6. Kod kapsamı (tüm paket)

Tüm paketin kod kapsamı (`coverage report`, satır+dal): `TOTAL                                3320     91    760     50    96%`. Eşik kontrolü (`tools/check_coverage.py`): **Statement %97.3 (eşik %80), Branch %92.4 (eşik %70) — sağlandı.** Ayrıntı: `Coverage_Report/index.html`, `Coverage_Report/coverage.txt`. Kapsam birim/entegrasyon/sistem için ayrı ayrı ölçülmemiştir; tek koşunun toplamıdır.

## 7. Yorum

- Entegrasyon klasöründeki tüm testler geçti.
- AI testlerinde yalnız `fake`/`rules` istemcileri kullanılmıştır (proje kuralı); gerçek LLM çağrısı yoktur.
- Atomiklik (stok düşümü + parça kaydı), katalog arama, seed ve istatistik akışları gerçek veritabanıyla denenmiştir.
- `TC-A-07` işareti yalnız otomatik kısmı gösterir; UAT sonucu `06_Validation/` belgelerindedir.
