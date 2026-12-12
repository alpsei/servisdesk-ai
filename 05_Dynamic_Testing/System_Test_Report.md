# Sistem Test Raporu

**Proje:** Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi
**Hazırlayan:** Alper Serin (Geliştirici + QA)
**Tarih:** 12.12.2026
**Test edilen sürüm:** `main` @ `ff04b64` (v1.1 düzeltmeleri dahil)

## 1. Kapsam

İki kaynaktan oluşur: (a) otomatik sistem testleri (`tests/system/`: HTTP üzerinden tam uygulama, roller, form akışları) ve işlevsel olmayan testler (`tests/nonfunctional/`: NFR-02 parola, NFR-03 erişim, NFR-04 yeniden başlatma, NFR-05 AI kesintisi, NFR-07 AI zaman aşımı); (b) Rabia Kayıkcı'nın manuel keşif testi.

## 2. Sonuç (otomatik)

| Ölçüt | Sistem (`tests/system`) | İşlevsel olmayan (`tests/nonfunctional`) | Toplam |
|---|---|---|---|
| Çalıştırılan test | 105 | 13 | 118 |
| Geçen | 105 | 13 | 118 |
| Kalan (Fail) | 0 | 0 | 0 |
| Testlerin süre toplamı | 53.4 sn | 65.3 sn | 118.7 sn |

Tüm paket: **444 passed in 146.17s (0:02:26)** (444 test, tek koşu, `raw/pytest_verbose.txt`).

## 3. Dosya bazında testler

### 3.1 Sistem testleri

| Dosya | Test | Süre (sn) | TC kimlikleri |
|---|---|---|---|
| `test_ai_page_fixes.py` | 6 | 4.1 | TC-S-08 |
| `test_ai_ui_labels.py` | 20 | 2.6 | TC-S-08, TC-S-09 |
| `test_ai_web.py` | 15 | 8.1 | TC-A-07, TC-S-08, TC-S-09 |
| `test_catalog_admin.py` | 26 | 14.6 | TC-S-07 |
| `test_catalog_web.py` | 22 | 3.6 | — (yardımcı test) |
| `test_login_roles.py` | 1 | 0.8 | TC-S-01 |
| `test_service_flow_web.py` | 11 | 9.1 | TC-S-02, TC-S-04, TC-S-06, TC-S-11, TC-S-13 |
| `test_service_gaps_web.py` | 4 | 10.5 | TC-S-03, TC-S-05, TC-S-10, TC-S-12 |

### 3.2 İşlevsel olmayan testler

| Dosya | Test | Süre (sn) | TC kimlikleri |
|---|---|---|---|
| `test_nfr02_passwords.py` | 3 | 0.6 | TC-N-02 |
| `test_nfr03_access.py` | 4 | 2.7 | TC-N-03 |
| `test_nfr04_restart.py` | 1 | 2.8 | TC-N-04 |
| `test_nfr05_ai_degradation.py` | 4 | 3.1 | TC-N-05 |
| `test_nfr07_ai_timeout.py` | 1 | 56.1 | TC-N-07 |

`test_nfr07_ai_timeout` gerçek zaman bekleyen tek testtir (50, 59 ve 61 sn gecikmeleri; `slow` işaretli) ve toplam süreyi belirler.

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

**Ortam notu (ilk koşu):** İlk koşuda 1 failed, 443 passed in 191.95s (0:03:11) sonucu alındı (`raw/kosu1_proxysiz_pytest_verbose.txt`). Başarısız test `tests/nonfunctional/test_nfr04_restart.py::test_records_survive_a_hard_process_restart`'tir. Neden uygulama hatası değil, çalıştırma ortamıdır: bu makinede Windows sistem proxy'si (`ProxyEnable=1`, `ProxyOverride` boş) tanımlı ve test, alt süreç olarak başlattığı uvicorn'un `/health` adresine `httpx2` ile istek atarken istekler proxy'ye gidiyor; yanıt `502` dönüyor, test 60 sn sonra "sunucu hazır olmadı" hatasıyla bitiyor. Aynı sunucuya `curl` ile doğrudan istek 200 döndü; `NO_PROXY=127.0.0.1,localhost` ayarıyla test tek başına geçti (1 passed). Resmi sayılar bu ayarla yapılan ikinci koşuya aittir; ilk koşu kaydı gizlenmeden saklanmıştır. Başka bir makinede proxy tanımlıysa aynı ayar gerekir.

## 5. Gerçek çıktıdan alıntı (`raw/pytest_verbose.txt`)

```
tests/system/test_ai_page_fixes.py::test_uncertain_info_is_a_single_sentence_on_the_page PASSED [ 31%]
tests/system/test_ai_page_fixes.py::test_unresolved_device_shows_only_message_and_no_ai_section_or_data PASSED [ 32%]
tests/system/test_ai_page_fixes.py::test_resolved_device_is_shown_under_the_title PASSED [ 32%]
tests/system/test_ai_page_fixes.py::test_no_product_within_budget_gets_an_explicit_message[DEV-01] PASSED [ 32%]
...
tests/nonfunctional/test_nfr02_passwords.py::test_every_password_field_is_an_argon2_hash_and_no_plaintext_is_stored PASSED [ 29%]
tests/nonfunctional/test_nfr02_passwords.py::test_logs_and_console_never_contain_known_passwords PASSED [ 29%]
tests/nonfunctional/test_nfr02_passwords.py::test_scanner_control_detects_a_planted_plaintext_password PASSED [ 29%]
...
444 passed in 146.17s (0:02:26)
```

İlk koşunun kısa özeti (`raw/kosu1_proxysiz_pytest_verbose.txt`):

```
FAILED tests/nonfunctional/test_nfr04_restart.py::test_records_survive_a_hard_process_restart
1 failed, 443 passed in 191.95s (0:03:11)
```

## 6. Manuel sistem testi (Rabia Kayıkcı)

Manuel keşif testi bu raporda yeniden yürütülmemiş, sonuç eklenmemiştir. Kaynak: [`Test_Yurutme_Raporu.md`](Test_Yurutme_Raporu.md) (MT-01 … MT-18, 11.12.2026, commit `c2e4cc9`; ekran kanıtları `kanit/`). Bulunan hatalar `07_Defect_Management/Bug_Report.xlsx` ve `Hata_Raporu.md` içindedir (DEF-01 … DEF-04, v1.1'de düzeltildi). Kabul testi (UAT) ayrı raporlardadır: `06_Validation/UAT_Raporu.md`, `UAT_Yeniden_Test_12.12.2026.md`.

## 6. Kod kapsamı (tüm paket)

Tüm paketin kod kapsamı (`coverage report`, satır+dal): `TOTAL                                3320     91    760     50    96%`. Eşik kontrolü (`tools/check_coverage.py`): **Statement %97.3 (eşik %80), Branch %92.4 (eşik %70) — sağlandı.** Ayrıntı: `Coverage_Report/index.html`, `Coverage_Report/coverage.txt`. Kapsam birim/entegrasyon/sistem için ayrı ayrı ölçülmemiştir; tek koşunun toplamıdır.

## 7. Yorum

- Otomatik sistem ve işlevsel olmayan testlerin tamamı (ikinci koşuda) geçti.
- Kapsanmayanlar: NFR-01 (yük/performans, Locust) bu koşuda çalıştırılmamıştır, `tests/nonfunctional/` altında Locust dosyası yoktur; sonuç yazılmamıştır. UAT'te açık kalanlar (AI kesintisi/zaman aşımının işveren ortamında denenmesi, yeniden başlatma kalıcılığı, teslim/iade gelir sayaçları) `06_Validation/UAT_Yeniden_Test_12.12.2026.md` içindedir.
- Manuel ve otomatik sonuçlar birbirinin yerine geçmez; ikisi de burada ayrı kaynaklarıyla belirtilmiştir.
