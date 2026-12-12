# Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi

Yazılım Doğrulama ve Geçerleme (V&V) dersi final projesi — 2026–2027 Güz, Doç. Dr. Serap ERGÜN.

> Bu proje yalnız çalışan bir uygulama değil, yazılım kalitesine ilişkin kanıt üretmeyi amaçlar.

## Ekip

| Rol | Üyeler |
|---|---|
| Geliştirici + QA | Alper Serin, Rabia Kayıkcı |
| İşveren (gereksinimler) | Zeynep Bahar Evcil, Dilara Bebek |

## Klasör yapısı

| Klasör | İçerik |
|---|---|
| `01_Requirements/` | [Proje vizyonu](01_Requirements/Project_Vision.pdf), [SRS](01_Requirements/SRS.pdf), [kullanıcı hikâyeleri](01_Requirements/User_Stories.pdf), [kullanım senaryoları](01_Requirements/Use_Case_Specs.pdf), [gereksinim incelemesi](01_Requirements/Requirements_Review.pdf) |
| `02_Test_Planning/` | [Test planı (PDF)](02_Test_Planning/Software_Test_Plan.pdf) ([md](02_Test_Planning/Software_Test_Plan.md)), [risk analizi](02_Test_Planning/Risk_Analysis.xlsx), [test senaryoları](02_Test_Planning/Test_Cases.xlsx), [izlenebilirlik matrisi](02_Test_Planning/Traceability_Matrix.xlsx), [test verisi](02_Test_Planning/Test_Data/) |
| `03_Application/` | Uygulama: `src/`, `tests/`, `tools/` |
| `04_Static_Verification/` | [Statik analiz raporu](04_Static_Verification/Static_Analysis_Report.pdf) ([md](04_Static_Verification/Statik_Analiz_Raporu.md)), [Kod inceleme raporu](04_Static_Verification/Code_Review_Report.pdf), [ham araç çıktıları](04_Static_Verification/raw/) |
| `05_Dynamic_Testing/` | [Birim test raporu](05_Dynamic_Testing/Unit_Test_Report.pdf), [entegrasyon test raporu](05_Dynamic_Testing/Integration_Test_Report.pdf), [sistem test raporu](05_Dynamic_Testing/System_Test_Report.pdf), [manuel test yürütme raporu](05_Dynamic_Testing/Test_Yurutme_Raporu.pdf) ([md](05_Dynamic_Testing/Test_Yurutme_Raporu.md); kanıtlar `kanit/`), [kod kapsamı raporu](05_Dynamic_Testing/Coverage_Report/index.html) ([coverage.txt](05_Dynamic_Testing/Coverage_Report/coverage.txt)), [ham test çıktıları](05_Dynamic_Testing/raw/) |
| `06_Validation/` | [UAT raporu](06_Validation/UAT_Report.pdf) ([md](06_Validation/UAT_Raporu.md)), [UAT yeniden test ve ek testler](06_Validation/UAT_Yeniden_Test_12.12.2026.md), kanıtlar `kanit/` |
| `07_Defect_Management/` | [Hata kayıtları (Bug_Report)](07_Defect_Management/Bug_Report.xlsx), [hata raporu](07_Defect_Management/Hata_Raporu.pdf) ([md](07_Defect_Management/Hata_Raporu.md)), [değişiklik talebi CR-01](07_Defect_Management/Change_Request_CR-01.md) |
| `08_Final_Assessment/` | [Kalite metrikleri](08_Final_Assessment/Quality_Metrics_Report.pdf), [V&V özeti](08_Final_Assessment/VV_Summary_Report.pdf), [bireysel katkılar](08_Final_Assessment/Individual_Contributions.pdf), [YZ kullanım beyanı](08_Final_Assessment/AI_Usage_Declaration.pdf), [QA final değerlendirmesi](08_Final_Assessment/QA_Final_Degerlendirme.md) |
| `.github/` | CI iş akışları, PR ve Issue şablonları |

## Sürümler

| Etiket | Commit | İçerik |
|---|---|---|
| `v1.0` | `9dcafd1` | İlk teslim: `feat/final-fixes` (PR #6) birleşimi. UAT ön testi bu sürümde yapıldı. |
| `v1.1` | v1.1 etiketinin gösterdiği commit (`git rev-parse v1.1^{commit}`) | `v1.0` + CR-01 (stok yeterliliği, FR-14 / AC-10.3, `325df5f`) + DEF-01…DEF-04 düzeltmeleri (`93811e8`, `f5b4dff`, `21a3611`, `9e962a0`) + doküman/rapor eklemeleri. |

## Gereksinimler

- **Python 3.12** (`pyproject.toml`: `requires-python >= 3.12`; 3.12.10 ile doğrulandı)
- Araç sürümleri `03_Application/requirements-dev.txt` içinde sabittir:

| Araç | Sürüm | Araç | Sürüm |
|---|---|---|---|
| pytest | 9.2.0 | ruff | 0.17.6 |
| pytest-cov | 7.1.0 | pylint | 4.2.0 |
| coverage | 7.18.0 | bandit | 1.9.4 |
| FastAPI | 0.166.0 | radon | 6.0.1 |
| uvicorn | 0.56.0 | | |

Tüm komutlar `03_Application/` klasöründen çalıştırılır.

## Kurulum

```bash
cd 03_Application

# Linux / macOS
python3.12 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements-dev.txt     # çalıştırma + test + statik analiz araçları
# yalnız uygulamayı çalıştırmak için: pip install -r requirements.txt
```

## Yapılandırma (ortam değişkenleri)

`.env.example` yalnız bir şablondur: uygulama `.env` dosyasını **otomatik okumaz** (`python-dotenv` bağımlılıkta yoktur); değerler ortam değişkeni olarak verilir. `.env` dosyası commit edilmez.

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `SECRET_KEY` | yok (**zorunlu**) | Oturum çerezini imzalar; yoksa uygulama başlamaz. Üretmek için: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | `sqlite:///./app.db` | SQLite dosyası |
| `APP_ENV` | `dev` | Ortam adı |
| `COOKIE_SECURE` | `false` | HTTPS arkasında `true` |
| `SESSION_MAX_AGE_S` | `28800` | Oturum süresi (sn) |
| `LLM_PROVIDER` | `rules` | `rules` (AI'sız kural tabanlı), `fake` (test/CI), `ollama`, `groq` |
| `AI_TOTAL_TIMEOUT_S` | `55` | AI süre bütçesi (sn); mutlak üst sınır 60 |
| `GROQ_API_KEY` | boş | Yalnız `LLM_PROVIDER=groq` için; değeri repoya, loga veya ekrana yazmayın. Yoksa/hata olursa sistem `rules` moduna düşer. |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model adı |
| `OLLAMA_URL`, `OLLAMA_MODEL` | `http://127.0.0.1:11434`, boş | `LLM_PROVIDER=ollama` için |

```bash
# Linux / macOS
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export PYTHONPATH=src

# Windows (PowerShell)
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
$env:PYTHONPATH = "src"
```

## Veri hazırlama (seed)

```bash
python -m app.cli seed
```

Veritabanı şemasını oluşturur; 10 cihaz, 40 ürün, 8 CPU destek satırı, 20 örnek hesap ve 51 sentetik servis kaydı yükler (temiz bir veritabanında alınan çıktı). Tekrar çalıştırmak çift kayıt üretmez ("Hesaplar zaten vardı; parola yeniden üretilmedi").

- Hesap parolaları seed sırasında **üretilir** ve yalnız ekrana **bir kez** yazılır; dosyaya, loga veya veritabanına açık metin gitmez (veritabanında yalnız argon2 özeti vardır). Saklamak isterseniz çıktıyı `seed_credentials.txt` dosyasına yönlendirin; bu dosya `.gitignore` içindedir ve commit edilmez: `python -m app.cli seed > seed_credentials.txt`
- Tek hesap eklemek için: `python -m app.cli create-user --role <rol> --email <e-posta> --name "<ad>"` (geçici parola yine bir kez gösterilir, ilk girişte değiştirilmesi istenir).
- Seed yönergesi: `03_Application/src/app/cli.py` (modül açıklaması) ve `.env.example`.

## Çalıştırma

```bash
uvicorn app.main:create_app --factory --app-dir src --host 127.0.0.1 --port 8000
```

Adres: <http://127.0.0.1:8000> (giriş sayfası `/login`, sağlık kontrolü `/health`). Önce yukarıdaki `SECRET_KEY` ve (seed için) `DATABASE_URL` ayarlanmış olmalıdır. Arayüz Türkçedir.

## Test

```bash
pytest                                              # tüm testler: 444
pytest tests/unit                                   # birim: 198
pytest tests/integration                            # entegrasyon: 128
pytest tests/system                                 # sistem: 105
pytest tests/nonfunctional                          # NFR: 13 (NFR-07 gerçek zaman bekler, ~1 dk)
pytest -m "not slow"                                # 60 sn'lik AI zaman aşımı testini atlar (443)

# kapsam (CI ile aynı komut: birim + entegrasyon + sistem = 431 test)
pytest tests/unit tests/integration tests/system --cov=src/app --cov-branch --cov-report=xml --cov-report=term-missing --cov-report=html
python tools/check_coverage.py coverage.xml --stmt 80 --branch 70
```

Beklenen sonuç: `444 passed` (tüm paket; temiz bir kopyada 12.12.2026'da `444 passed in 100.71s`); CI'daki 431 testlik koşuda statement %97.0, branch %92.0 (eşikler %80 / %70). Her test `@pytest.mark.tc("TC-…")` ve `@pytest.mark.req("…")` taşır; sonuçlar `03_Application/results.json` dosyasına yazılır (commit edilmez).

> **Sistem proxy'si uyarısı:** Windows'ta sistem proxy'si tanımlıysa ve yerel adresler proxy dışında bırakılmamışsa, `tests/nonfunctional/test_nfr04_restart.py` yerel sunucuya `502` alıp zaman aşımına düşebilir (uygulama hatası değildir). Çözüm: `NO_PROXY=127.0.0.1,localhost` ortam değişkenini ayarlayın. Ayrıntı: `05_Dynamic_Testing/System_Test_Report.pdf`.

Kapsam raporu (HTML): `pytest --cov-report=html` ile `03_Application/htmlcov/`; teslim edilen kopya `05_Dynamic_Testing/Coverage_Report/`.

## Statik analiz

```bash
ruff check src tests tools
pylint src/app
radon cc -s -a src/app          # döngüsel karmaşıklık
radon mi -s src/app             # bakım yapılabilirlik indeksi
bandit -r src/app               # güvenlik taraması
```

Ham araç çıktıları ve yorum: `04_Static_Verification/`.

## CI (GitHub Actions)

İş akışı: `.github/workflows/ci.yml`. Her `push` ve `pull_request` üzerinde çalışır (Python 3.12, ubuntu-latest):

- **quality:** `ruff check` (hata verirse iş başarısız olur), `pylint` ve `bandit` (bilgi amaçlı, iş akışını kırmaz), `radon`. Çıktılar `static-analysis` artefaktına yüklenir.
- **test:** `pytest tests/unit tests/integration tests/system` (`LLM_PROVIDER=fake`) + `tools/check_coverage.py` (statement ≥ %80, branch ≥ %70; altında iş kırmızı olur). `test-results` artefaktı: `junit.xml`, `coverage.xml`, `htmlcov`, `results.json`.

Koşuların sonuçları: <https://github.com/alpsei/servisdesk-ai/actions> (her koşuda yeşil/kırmızı durum ve artefaktlar). Örnek başarılı koşu (`main`, `7f53327`): <https://github.com/alpsei/servisdesk-ai/actions/runs/49009356283>.

### Kontrollü başarısız ve başarılı çalışma (yönerge)

- **Dal:** `ci/kontrollu-basarisiz-ornek` (`main`'e birleştirilmedi, merge edilmeyecek).
- **Koşu #54, commit `4bf25ab`: KIRMIZI.** `tests/unit/test_pricing.py::test_golden_example_2x750_plus_500_labor_10_percent` testinin beklentisi bilinçli olarak `180_000` → `190_000` yapıldı; CI bu testte başarısız oldu (uygulama kodu değişmedi).
- **Koşu #55, commit `2e6fccf`: YEŞİL.** Aynı değişiklik `git revert` ile geri alındı, CI geçti.
- **Bağlantı:** <https://github.com/alpsei/servisdesk-ai/actions?query=branch%3Aci%2Fkontrollu-basarisiz-ornek>
- **Anlamı:** CI hatayı yakalıyor ve düzelince yeşile dönüyor; bu kontrollü bir örnektir, gerçek hata değildir.
