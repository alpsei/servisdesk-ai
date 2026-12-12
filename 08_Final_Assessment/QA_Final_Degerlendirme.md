# QA Final Değerlendirmesi

**Proje:** Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi
**Hazırlayan (QA):** Rabia Kayıkcı
**Tarih:** 11.12.2026
**Değerlendirilen sürüm:** `feat/final-fixes` dalı (PR #6), commit `c2e4cc9`

## 1. Genel durum

Uygulamanın temel servis akışı (kayıt → teşhis → teklif → müşteri onayı → tamir → ödeme) ve bu akıştaki iş kuralları manuel testte doğru çalışmıştır. Bulunan 4 hatanın hiçbiri kritik ya da yüksek değildir. En önemlisi (DEF-01) girdi doğrulamasındaki bir eksikliktir.

Kalan en büyük açık, kullanıcı kabul testinin (UAT) ve ölçüm gerektiren üç kalite gereksiniminin (yük, kullanılabilirlik, AI kalitesi) yapılmamış olmasıdır. Bu nedenle hiçbir gereksinim "tam kapsanmış" durumda değildir.

## 2. Test sonuçlarının özeti

| Kaynak | Toplam | Pass | Fail | Partial | Not Run |
|---|---|---|---|---|---|
| Tasarlanan TC'ler (Test_Cases.xlsx) | 69 | 58 | 0 | 1 | 10 |
| Manuel keşif testi (11.12.2026) | 18 | 15 | 2 | 1 | 0 |

- **Gereksinim kapsamı:** 28 gereksinimin 26'sı kısmi, 2'si (NFR-01, NFR-06) kapsanmamış. İş kurallarının 16'sı da kısmi.
- **Otomatik test ve kapsam yüzdeleri:** QA görev rehberinde 416 testin geçtiği, satır kapsamının %96,9, dal kapsamının %91,6 olduğu belirtilmiştir. Test_Cases.xlsx'teki "Sonuç Özeti" ise 216 test kaydı gösterir. Bu sayılar QA tarafından yeniden çalıştırılarak doğrulanmamıştır.

## 3. Bulunan hatalar

| ID | Başlık | Şiddet |
|---|---|---|
| DEF-01 | Telefon alanı rakam içermeyen değeri kabul ediyor | Orta |
| DEF-02 | Durum geçmişindeki saat UTC olarak gösteriliyor | Düşük |
| DEF-03 | Boş ürün koduyla teklifte anlamsız hata mesajı | Düşük |
| DEF-04 | Teklif formunda hata sonrası girilen değerler siliniyor | Düşük |

Ayrıntı: `07_Defect_Management/Hata_Raporu.md`.

## 4. Güçlü yönler (testle gözlenen)

- Para hesabı tamsayı kuruşla yapılıyor. Teklif örneğinde (3.000 TL, %25) sonuç doğru: 2.250,00 TL.
- İş kuralları arayüzde de uygulanıyor. Sırası gelmemiş işlem düğmeleri pasif ve nedenini açıklıyor (BR-04, BR-06).
- Rol ve sahiplik kontrolleri müşterinin yetkisiz sayfalara erişimini engelliyor.
- AI arama, kural tabanlı modda prompt injection ve kişisel veri isteklerini reddediyor. AI kapalıyken kullanıcı bilgilendiriliyor ve manuel arama sunuluyor (NFR-05).

## 5. Kalan riskler

| Risk | Etki | Durum |
|---|---|---|
| UAT yapılmadı | Ürünün işveren beklentisini karşıladığı doğrulanmadı | Açık |
| Yük testi (NFR-01) yapılmadı | 20 eş zamanlı kullanıcıda yanıt süresi bilinmiyor | Açık |
| Kullanılabilirlik testi (NFR-06) yapılmadı | Görev başarı oranı ölçülmedi | Açık |
| AI kalite ölçümü (NFR-08) yapılmadı; AI yalnız `rules` modunda denendi | Gerçek dil modeliyle guard davranışı belirsiz | Açık |
| AI ret listesi kalıp tabanlı | Denenmemiş ifadeler yakalanmayabilir | Bilinen sınır |
| Guard'ın stok/süre denetimi ürün bazlı değil | AI açıklamasında yanlış stok veya süre gözden kaçabilir | Bilinen sınır |
| DEF-01 açık | Geçersiz telefonlu müşteri kaydı oluşabilir | Açık |

## 6. UAT ve Change Request

UAT sonucu: `06_Validation/UAT_Raporu.md` dosyasına işlenecektir. UAT'tan Change Request çıkarsa v1.1 kodu geliştirici (Alper Serin) tarafından yazılır; QA, regresyon testinin sonucunu bu bölüme ve hata raporuna ekler.

## 7. QA görüşü

Rapor tarihi itibarıyla uygulama, test edilen temel akışlarda iş kurallarına uygun çalışmaktadır. Teslim edilebilir durumdadır; ancak UAT ve üç ölçüm testi yapılmadığından kalite kanıtı eksiktir ve bu durum yukarıda açıkça belirtilmiştir. DEF-01'in v1.1'de düzeltilmesi önerilir.
