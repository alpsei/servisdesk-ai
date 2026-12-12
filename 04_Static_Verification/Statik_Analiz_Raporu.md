# Statik Analiz Raporu (önce / sonra)

Kapsam: `03_Application/src/app` (kaynak kod). Tüm sayılar `raw/` altındaki gerçek araç çıktılarından alınmıştır;
hiçbiri elle üretilmemiştir.

| Kayıt | Dosyalar | Alındığı durum |
|---|---|---|
| **Önce** | `raw/*_onceki.txt` | Refaktörden önce (commit `5de3ff7` + temiz çalışma ağacı) |
| **Sonra** | `raw/*_sonra.txt` | Refaktörden sonra (commit `f1d3905`) |

Her dosya `03_Application/` dizininden `PYTHONUTF8=1 PYTHONPATH=src` ile üretilmiştir. Araç sürümleri:
Python 3.12.10 · ruff 0.17.6 · pylint 4.2.0 · bandit 1.9.4 · radon 6.0.1 · pytest 9.2.0 · coverage.py 7.18.0.

## 1. Araçlar

| Araç | Ne için | Komut |
|---|---|---|
| radon cc | Döngüsel karmaşıklık (A: 1-5, B: 6-10, C: 11-20, D: 21-30 …) | `python -m radon cc -s -a src/app` |
| radon mi | Bakım yapılabilirlik indeksi | `python -m radon mi -s src/app` |
| pylint | Kod kalitesi (eşik: 10/10, `fail-under = 10`) | `python -m pylint src/app` |
| ruff | Lint + biçim denetimi | `python -m ruff check src tests tools` ve `ruff format --check` |
| bandit | Güvenlik taraması | `python -m bandit -r src/app` |
| pytest-cov | Davranışın korunduğu ve kapsamın düşmediği | `pytest tests/unit tests/integration tests/system --cov=src/app --cov-branch` |

## 2. Özet karşılaştırma

| Ölçüt | Önce | Sonra |
|---|---|---|
| radon: C sınıfı (11-20) fonksiyon | **16** | **0** |
| radon: B sınıfı (6-10) blok | 48 | 69 |
| radon: A sınıfı (1-5) blok | 325 | 350 |
| radon: toplam blok | 389 | 419 |
| radon: ortalama karmaşıklık | A (3,131) | A (2,979) |
| radon: tüm blokların karmaşıklık toplamı | 1218 | 1248 |
| radon mi: A dışı dosya | `services/catalog.py` B (12,75) | `services/catalog.py` B (12,24) |
| pylint | 10,00 / 10 | 10,00 / 10 |
| ruff check / format | temiz / 105 dosya biçimli | temiz / 105 dosya biçimli |
| bandit (5177 → 5246 satır) | 0 bulgu (düşük/orta/yüksek 0) | 0 bulgu |
| pytest (unit+integration+system, coverage koşusu) | 393 geçti | 403 geçti (+10: yeni filtre testleri) |
| Kapsam: statement / branch (`src/app`) | %96,9 / %91,5 | %96,9 / %91,6 |

Tam koşu (nonfunctional ve `slow` dahil, `pytest tests`): **416 geçti, 0 başarısız**.

Kapsam düşmedi (statement %96,9 → %96,9; branch %91,5 → %91,6).

## 3. C sınıfı fonksiyonlar (16): önce / sonra

Görev metninde "8 C sınıfı fonksiyon" yazıyordu; "önce" çıktısında **16** tane vardır, hepsi ele alınmıştır.

| Dosya | Fonksiyon | Önce | Sonra | Yapılan |
|---|---|---|---|---|
| `ai/pipeline.py` | `_search_payload` | C (12) | B (6) | Satır içeriği ve izinli veri kümesi `_search_row_payload`, `_search_allowed` olarak ayrıldı |
| `ai/pipeline.py` | `_hardware` | C (11) | A (5) | Cihaz çözümleme `_resolve_search_device`e taşındı |
| `ai/providers.py` | `summarize_error_body` | C (11) | B (6) | JSON hata özeti `_json_error_summary` oldu |
| `ai/rules.py` | `parse_query` | C (16) | B (6) | Donanım niyeti `_hardware_intent`, RAM kapasitesi `_ram_capacity` oldu |
| `domain/guard.py` | `check_response` | C (12) | A (2) | `_id_violations`, `_amount_violations`, `_forbidden_violations` |
| `domain/money.py` | `tl_to_kurus` | C (14) | A (5) | `_int_to_kurus`, `_decimal_to_kurus`, `_text_to_kurus` |
| `domain/state_machine.py` | `check_transition` | C (13) | A (4) | `_check_customer_approval`, `_check_staff_transition` |
| `domain/compat/gpu.py` | `check_gpu` | C (15) | A (3) | G2/G3/G5 kuralları `_check_pcie_slot`, `_check_psu`, `_check_length` oldu |
| `domain/compat/parsing.py` | `parse_connectors` | C (12) | B (6) | Ayrıştırma `_connector_pairs`e ayrıldı |
| `domain/compat/planner.py` | `plan` | C (13) | B (7) | Girdi doğrulama `_validate_plan_inputs` oldu |
| `domain/compat/ssd.py` | `_check_slot` | C (16) | B (7) | `_check_key`, `_check_capacity`, `_check_pcie_gen` |
| `domain/compat/ssd.py` | `check_ssd` | C (12) | A (4) | Yuva kararı `_decide` oldu |
| `services/catalog.py` | `compare_products` | C (18) | A (5) | `_select_compare_products`, `_unique_codes`, `_require_comparable` |
| `services/catalog.py` | `parse_specs` | C (15) | B (7) | `_split_spec_line`, `_spec_value` |
| `services/catalog.py` | `_group_rows` | C (12) | B (10) | Satır kurma `_search_row` oldu |
| `services/catalog.py` | `resolve_device` | C (11) | B (7) | Ad eşleştirme `_name_matches` oldu |

Kural: yalnız yapı değişti (bir fonksiyon, davranışı aynı küçük fonksiyonlara bölündü). Koşullar, hata mesajları,
hata sırası, sınır değerleri ve bulgu sıraları korundu. Hiçbir fonksiyon "dokunulmadı" kategorisinde kalmadı.

## 4. Bulunan sorunlar ve yapılanlar

| Bulgu | Kaynak | Durum |
|---|---|---|
| 16 fonksiyon C sınıfı (karmaşıklık 11-18) | radon | Düzeltildi: sonra 0 C |
| ruff lint ve biçim | ruff | Bulgu yok (önce ve sonra) |
| Kalite uyarısı | pylint | Bulgu yok, 10,00/10 (önce ve sonra) |
| Güvenlik bulgusu | bandit | Bulgu yok (önce ve sonra) |

## 5. Dikkat edilecekler (dürüst notlar)

- **Toplam karmaşıklık arttı** (1218 → 1248; +30): her bölme fonksiyon başına küçük bir taban ekler. Ortalama düştü
  (3,131 → 2,979) çünkü blok sayısı arttı (389 → 419). Hedef (en kötü fonksiyonları sadeleştirmek) sağlandı;
  toplam sade kod miktarı düşmedi.
- **B sınıfı blok sayısı 48 → 69:** önceki 16 C fonksiyonun 9'u B'ye, 7'si A'ya indi ve 12 yeni yardımcı B (6-9) çıktı.
  En yüksek yeni değer: `_group_rows` B (10), `ssd._decide` B (9).
- **Bakım indeksi:** `services/catalog.py` B (12,75 → 12,24) hâlâ A değil; dosya büyük (kataloğun hem arama hem
  yönetici kodu burada). Bu dosyanın bölünmesi bu görevin kapsamı dışında bırakıldı.
- **Davranış doğrulaması:** Her refaktör adımından sonra `pytest` (`-m "not slow"`) çalıştırıldı ve geçti.
  Bu testler davranışı kanıtlar ama olmayan bir davranışı yakalayamaz: kapsam dışı dallar varsa (şu an %91,6 branch)
  bu dallarda değişiklik fark edilmeyebilir.
- Bu rapor yalnız `src/app` için geçerlidir; `tests/` ve `tools/` için radon/pylint çalıştırılmadı (ruff
  üçünü de kapsıyor).
