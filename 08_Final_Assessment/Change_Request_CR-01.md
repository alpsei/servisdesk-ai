# Değişiklik Talebi CR-01: Yetersiz stoklu ürün "Uygun" listelenmez

| Alan | Değer |
|---|---|
| CR kimliği | CR-01 |
| Tarih | 12.12.2026 |
| Sürüm | v1.0 → v1.1 (dal `fix/v1.1-stok`, kod commit'i `325df5f`) |
| Hazırlayan | Geliştirici + QA ekibi |
| Durum | Uygulandı ve doğrulandı (v1.1) |

## 1. Kaynak

UAT ön testinde işveren ekip **TC-A-06** senaryosunda hatayı buldu: DEV-01 + RAM + 32 GB + 5.000 TL aramasında PRD-04 (stok 1) için 2 adet gerekiyordu, ürün yine de uygun listeleniyordu. Kayıt kaynağı: UAT bulgusu (`06_Validation/UAT_Raporu.md`).

Kök neden bizim tarafımızdaydı: `filter_status` stoğu yalnız "yalnız stokta olanlar" bayrağı açıkken denetliyordu. Bu davranışı test tasarımımız (DT-3 F1/F2 ve TC-U-21) "stok yalnız gösterilir" diye doğru kabul ettiği için otomatik testler hatayı yakalayamadı.

## 2. Etkilenen gereksinimler

| Kaynak | İçerik | Sorun |
|---|---|---|
| SRS FR-14 | "Stokta olan ürün istendiğinde stok miktarı istenen adedi karşılamalıdır; diğer durumlarda stok bilgisi gösterilmelidir." | İkinci cümle, stok istenmediğinde yalnız gösterilmesine izin veren bir okuma doğuruyor. |
| User Stories AC-10.3 | Stok 1, istenen 2 → "ürün yeterli stok varmış gibi gösterilmez." | İlk okumamızla çelişiyor. |

Çelişki **ADR-31** ile çözüldü (`docs/DECISIONS.md`, yerel): AC-10.3 somut ve test edilebilir kabul ölçütü olduğundan esas alındı. SRS metni değiştirilmedi; işveren ekibe yorum netleştirmesi önerilir (teyit bekliyor).

## 3. Değişiklik

- Stok < gereken adet ise ürün/kombinasyon **her zaman** elenir (`EXCLUDED_STOCK`). Neden metni: "Stok yetersiz (stok N, gereken M)".
- Kullanıcı stok istemese de uygulanır; stok yeterliyse stok bilgisi yine gösterilir.
- Manuel arama ve AI arama aynı planner yolunu kullanır; kararı yine kod verir (`domain/compat`), LLM değil.
- `in_stock_only` bayrağı plan, arama servisi, AI hattı ve arama formundan kaldırıldı. Katalog **listeleme** sayfasındaki "Yalnız stokta olanlar" filtresi uyumluluk kararıyla ilgisiz olduğundan bu CR'ın kapsamı dışındadır.
- Risk: düşük. Değişiklik yalnız eleme yönündedir (daha az öneri); yanlış öneri riskini azaltır. Boş sonuç oranı artabilir; bu durumda neden metni gösterilir.

## 4. Etkilenen testler ve test tasarımı

| Öğe | Değişiklik |
|---|---|
| `Test_Cases.xlsx` Karar Tabloları DT-3 F1/F2 | Beklenti düzeltildi: stok < adet ise elenir. |
| DT-3 F4–F7 | "Stoklu istendi" girdisi kaldırıldı (— kaldırıldı); sonuçlar değişmedi (F1/F2 ile aynı kural). |
| TC-U-21 (Tasarım D22, H22, J22) | Bayraksız stok yeterliliği ifadesine güncellendi. |
| `Software_Test_Plan.md` DT-3 satırı | "stoklu istendi/istenmedi" kaldırıldı. |
| `Test_Data/queries.yaml` Q-04 | PRD-40 (stok 0) beklenen listeden çıkarıldı. |
| Yeni testler | `tests/unit/test_stock_sufficiency.py` (TC-U-21, FR-14: sınır değerler stok = adet, adet − 1, 0) ve `tests/integration/test_stock_sufficiency_db.py` (TC-S-08, FR-14: gerçek DB'de TC-A-06 yeniden üretimi). İki dosyada toplam 8 test. |

Her tasarım değişikliği hücrede "v1.1: CR-01" notuyla işaretlidir.

## 5. v1.1'de yapılanlar

1. CR-01 düzeltmesi (`325df5f`).
2. UAT/QA sonrası hata düzeltmeleri ayrı commit'lerde: DEF-01 (`93811e8`), DEF-02 (`f5b4dff`), DEF-03 (`21a3611`), DEF-04 (`9e962a0`). Issue'lar (#7–#10) yeniden test sonrası QA tarafından kapatılacaktır.
3. Test tasarımı ve dokümanların tutarlılığı (DT-3, TC-U-21, STP) ve karar kaydı (ADR-31).
4. Sonuçlar sürüm bazında kaydedildi: `Test_Cases.xlsx` "Yürütme" ve `Traceability_Matrix.xlsx` sütunlarında v1.0 ve v1.1 ayrı.

## 6. Regresyon sonucu (gerçek koşular)

| | v1.0 | v1.1 |
|---|---|---|
| Commit | `9dcafd1` (etiket v1.0; temiz worktree) | `3cc46c4` (kod; sonraki commit'ler yalnız doküman/veri) |
| pytest (nonfunctional dahil, `NO_PROXY=127.0.0.1,localhost`) | 416 geçti | 444 geçti |
| Test_Cases.xlsx (69 TC) | 58 Pass · 1 Partial · 10 Not Run · 0 Fail | 58 Pass · 1 Partial · 10 Not Run · 0 Fail |
| Gereksinim kapsamı (28) | 26 kısmi · 2 kapsanmamış (NFR-01, NFR-06) | 26 kısmi · 2 kapsanmamış (NFR-01, NFR-06) |

- v1.1'deki 28 ek test, CR-01 testleri (8) ile DEF-01…04 testlerini ve araç testini içerir. Başarısız test yoktur.
- Statik analiz (v1.1): ruff temiz, pylint 10,00/10, bandit bulgusuz; kapsam: statement %96,9 / branch %91,6 (eşikler %80 / %70). Ham çıktılar `04_Static_Verification/raw/`.
- Not Run kalan 10 TC ve Partial 1 TC v1.0 ile aynıdır; bu CR ile ilgili değildir (UAT, yük ve kullanılabilirlik ölçümleri bekliyor).
- Bu CR'a özgü doğrulama: TC-A-06 senaryosu otomatik olarak yeniden üretildi (TC-S-08) ve geçti. UAT'ta TC-A-06'nın yeniden koşulması QA'ya bırakılmıştır; bu belge o sonucu içermez.

## 7. Açık noktalar

- FR-14 metninin işveren ekibe yorum netleştirmesi olarak bildirilmesi (ADR-31, teyit bekliyor).
- Katalog liste sayfasındaki "Yalnız stokta olanlar" filtresi korunmuştur; kaldırılması ayrı karardır.
