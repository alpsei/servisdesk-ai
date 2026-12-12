# Statik analiz ve kapsam: ham çıktılar

Bu dizindeki `*.txt` dosyaları araçların **değiştirilmemiş gerçek çıktısıdır** (özet değil).
Her dosya aşağıdaki komutla, `03_Application/` dizininden üretilir. Çıkış kodu, ilgili dosyanın
sonunda `[exit N]` olarak yazılıdır (`ruff.txt`, `pylint.txt`, `bandit.txt`).

| Dosya | Komut |
|---|---|
| `ruff.txt` | `python -m ruff check src tests tools` ve `python -m ruff format --check src tests tools` |
| `pylint.txt` | `python -m pylint src/app` (eşik: `fail-under = 10`, `pyproject.toml`) |
| `bandit.txt` | `python -m bandit -r src/app` |
| `radon.txt` | `python -m radon cc -s -a src/app` ve `python -m radon mi -s src/app` |
| `coverage.txt` | `python -m pytest tests/unit tests/integration tests/system --cov=src/app --cov-branch --cov-report=term-missing`, ardından `python tools/check_coverage.py cov.xml --stmt 80 --branch 70`; aynı işlem yalnız `--cov=src/app/services` için |
| `pytest.txt` | `python -m pytest -p no:cacheprovider tests` |

Windows'ta Türkçe karakterler için komutlardan önce `PYTHONUTF8=1` ayarlanır.

## Araç sürümleri (üretim anında)

Python 3.12.10 · ruff 0.17.6 · pylint 4.2.0 · bandit 1.9.4 · radon 6.0.1 · pytest 9.2.0 · coverage.py 7.18.0

## Yeniden üretmek

```bash
cd 03_Application
source .venv/Scripts/activate          # Windows Git Bash; Linux: .venv/bin/activate
export PYTHONUTF8=1
python -m ruff check src tests tools > ../04_Static_Verification/raw/ruff.txt
```

Diğer dosyalar için tablodaki komutları aynı biçimde yönlendirin. Çıktılar elle düzenlenmez; kod
değiştiğinde yeniden üretilir ve bu dosyaların tarihi ile `git log` birlikte okunur.

## Kapsam notu

`coverage.txt` üç ölçüm içerir: tüm `src/app`, yalnız `src/app/services` ve yalnız AI + katalog/arama modülleri (`app.ai`, `app.web.ai_routes`, `app.services.catalog`, `app.services.seed`, `app.web.catalog_routes`, `app.cli`). Üçü de eşikleri
(statement ≥ %80, branch ≥ %70) bu üretimde sağlamıştır; eşikler QA_STRATEGY'dedir.
