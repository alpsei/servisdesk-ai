# Kullanıcı Kabul Testi (UAT) Raporu

**Proje:** Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi
**UAT'ı yapan (işveren ekip):** Zeynep Bahar Evcil, Dilara Bebek
**Kayıt tutan (QA):** Rabia Kayıkcı
**Tarih:** 12.12.2026 (ön test). Yeniden test tarihi: ____.12.2026
**Test edilen sürüm:** `v1.0` (commit `9dcafd1`, PR #6 merge'i). Test sırasında çalışan kod PR #6'nın son hali (`c2e4cc9`) idi. İşveren ekibin kayıt belgesi, test anında sürüm etiketinin doğrulanmadığını belirtmiştir; `v1.0` etiketi test sonrasında atılmıştır.
**Durum:** Ön test tamamlandı, nihai kabul kararı **bekliyor**.

## 1. Yöntem

- Senaryolar `02_Test_Planning/Test_Cases.xlsx` içindeki TC-A-01 … TC-A-08'dir (Tasarım sayfası).
- UAT'ı geliştirici ekip değil, bağımsızlık için işveren ekip yürütmüştür. QA yalnız uygulamayı hazırlamış ve sonucu kaydetmiştir.
- İşveren ekip uygulamayı, geliştirici bilgisayarında çalışan ve geçici bir internet adresiyle açılan test ortamında kullanmıştır (Microsoft Edge). Ekran görüntüleri ve kayıtları `06_Validation/kanit/` klasöründedir.
- Kaynak: işveren ekibin "Teknik Servis · UAT ön test kaydı" belgesi (12.12.2026). Aşağıdaki sonuçlar bu belgeden olduğu gibi aktarılmıştır, QA tarafından yeniden yorumlanmamıştır.
- Sonuç ifadeleri: işveren ekibin "Kısmi" ifadesi Partial, "Yürütülmedi" ifadesi Not Run olarak yazılmıştır.

## 2. Senaryolar ve sonuçlar (ön test, v1.0)

| TC | Senaryo | Beklenen sonuç (özet) | Sonuç | Uygulayan | Not / Issue |
|---|---|---|---|---|---|
| TC-A-01 | İlk giriş ve güvenli erişim | Geçici parolayla giriş, zorunlu parola değişimi; kullanılmış geçici parola reddedilir | Partial | İşveren ekip | Müşteri hesabıyla giriş yapıldı, panel açıldı. Kullanılmamış geçici parolayla ilk giriş koşulu doğrulanamadı; zorunlu parola değişimi ve geçici parolanın kullanımdan kalkması doğrulanmadı. |
| TC-A-02 | Müşteri/cihaz kaydı ve teknisyen ataması | Takip no oluşur; 9 karakterlik açıklama reddedilir; atama kaydedilir; müşteri atama yapamaz | Partial | İşveren ekip | Teknisyen sentetik kayıt oluşturdu (SRV-20261212-00001, "Teslim alındı"). Yönetici kaydı Teknisyen 5'e atadı. Kısa açıklama, mevcut müşteriyle ikinci kayıt ve diğer alt adımlar yapılmadı. |
| TC-A-03 | Ücret, teklif onayı ve ret | Nihai ücret 1.800,00 TL; geçersiz teklif reddedilir; onaysız tamir engellenir | Partial | İşveren ekip | %31 indirimle servis "Arıza inceleniyor" durumunda kaldı (reddedildi). 2 × 2.500 TL + 500 TL işçilik + %10 indirim: 4.950 TL, "Müşteri onayı bekleniyor". Özgün 1.800 TL örneği ve müşteri onay/ret adımları yapılmadı. |
| TC-A-04 | Parça/stok, durum ve geçmiş | Stok doğru düşer; yetersiz stokta kayıt oluşmaz; başkasının kaydına erişim reddedilir | Partial | İşveren ekip | Müşterinin kendi servis geçmişi açıldı. Stok tüketimi, terminal servis ve yeniden başlatma sonrası kalıcılık alt adımları yapılmadı. |
| TC-A-05 | Ödeme, teslim ve tamirsiz iade | Ödenmemiş teslim engellenir; tamirsiz iade gelire sayılmaz | Not Run | İşveren ekip | Ödemesi tamamlanmış teslime hazır örnek ve karşılaştırma kayıtları hazır değildi. Paylaşılan ortamdaki mevcut kayıtların durumları değiştirilmedi. |
| TC-A-06 | Donanım arama, bütçe ve karşılaştırma | Yalnız uyumlu ürün önerilir; bütçeyi aşan kombinasyon ve yetersiz stok önerilmez | **Fail** | İşveren ekip | DEV-01, RAM, 32 GB, 5.000 TL, belleği değiştirme seçiminde PRD-04, 2 adet, 4.800 TL ile "Uygun" gösterildi. Katalog stoku 1 adetti. Aynı öneri doğal dil aramasında da çıktı. Kanıt: `TC-A-06-katalog-stok.png`, `TC-A-06-stok-onerisi.png`. Issue: ____ (açılınca yazılacak) |
| TC-A-07 | Geçmiş analizi ve AI kesintisi | Kaynak ID'li ortalama; yetersiz veride uyarı; kişisel veri ifşa edilmez | Partial | İşveren ekip | Bellek kategorisi geçmiş analizinde 7 benzer kayıt ve kaynak numaraları gösterildi; sonuç 1.687,14 TL ve 5,7 gün. Bu veri senaryodaki kontrollü üç kayıt kümesiyle aynı değil. AI kesintisi ve zaman aşımı denenmedi. |
| TC-A-08 | Yönetim istatistikleri ve katalog | Gelir yalnız normal teslimden; müşteri istatistiğe erişemez | Partial | İşveren ekip | Yönetici istatistikleri açıldı: 44 tamamlanmış tamir, 82.780 TL gelir, gelirden ayrı 6 tamirsiz iade. İstatistik bağlantısı müşteri menüsünde yok. Katalog ekleme ve kontrollü toplam doğrulaması yapılmadı. |

Ayrıntılı adımlar `Test_Cases.xlsx` dosyasının "Tasarım" sayfasındadır.

## 3. Sonuç özeti (ön test)

| Durum | Adet |
|---|---|
| Pass | 0 |
| Fail | 1 (TC-A-06) |
| Partial | 6 (TC-A-01, 02, 03, 04, 07, 08) |
| Not Run | 1 (TC-A-05) |

**Kabul kararı (işveren ekip):** Bekliyor. İşveren ekibin ön test değerlendirmesine göre, stok önerisi düzeltilip yeniden sınanana ve eksik adımlar yürütülene kadar nihai karar verilmeyecektir. Değerlendirici grup onayı ve geliştirici ekip yanıtı da beklemektedir.

**Gerekçe ve Change Request:**

- **CR-01 (TC-A-06):** Stok, istenen adetten azsa ürün "Uygun" önerilmemelidir. Düzeltme `v1.1` kapsamındadır. Düzeltilip yeniden sınanacaktır, sonuç "Yeniden test" bölümüne yazılacaktır.
- İşveren ekip kalan adımların tamamlanması için şunları istemiştir: test bağlantısının hangi sürüm ve commit'e ait olduğu, zorunlu ilk parola değişimi için kullanılmamış bir müşteri geçici parolası, teklif onay/ret, ödeme ve teslim adımları için sentetik servis kayıt numaraları, AI kesintisi ve yeniden başlatma sonrası kalıcılık testi için bir zaman. Bu istekler geliştirici ekip tarafından karşılanacaktır.

## 4. Yeniden test (v1.1) — doldurulacak

| TC | v1.1 sonucu | Not |
|---|---|---|
| TC-A-01 … TC-A-08 | | |

**Nihai kabul kararı (işveren ekip):** Kabul / Koşullu kabul / Ret: __________

## 5. Not

UAT yapılmamış ya da tamamlanmamış senaryo yapılmış gibi kaydedilmez: tamamlanmayan adımlar Partial, hiç yapılmayanlar Not Run olarak işaretlenir ve nedeni yazılır.
