# UAT yeniden test ve ek testler — 12.12.2026

(`UAT_Raporu.md` ön test raporunun devamıdır; o dosya değiştirilmemiştir.)

**Kaynak:** İşveren ekibin yazılı mesajı (`06_Validation/kanit/Isveren_Mesaji_12.12.2026.txt`, 12.12.2026 ~20:26, sohbet üzerinden alındı), "UAT ek test sonuçları" ve "TC-A-06 yeniden test" belgeleri, `Ek_Test_Sonuclari.json` ve ekran görüntüleri (`06_Validation/kanit/`). Aşağıdaki sonuçlar bu kaynaklardan olduğu gibi aktarılmıştır.

**Ortam:** İşverenin geçici test tüneli (Microsoft Edge/Chromium). Tünelde uygulamanın commit'i görünmedi. Ekip `b3670df` commit'ini bildirdi; açılan uygulama üzerinde doğrulanamadı. Ekibimiz yerelde `git diff --stat b3670df HEAD -- 03_Application` ile kod farkı olmadığını doğruladı: `4ef67f2` ile `b3670df` arasında yalnız doküman değişti (bu, tünelin hangi commit'i çalıştırdığını doğrulamaz).

| TC | Durum (v1.1) | Gözlem | Kalan kapsam |
|---|---|---|---|
| TC-A-01 | Pass | Müşteri ilk girişte zorunlu parola değiştirmeye yönlendirildi; korunan ekran engellendi; yeni parolayla servis açıldı; geçici parola reddedildi. | – |
| TC-A-02 | Partial | 9 karakter reddedildi, 10 kabul edildi; aynı müşteriye ikinci servis açıldı; yönetici mevcut teknisyeni yeni servise atadı. | Yeni teknisyen hesabı ve müşteriyle atama denemesi tamamlanmadı. |
| TC-A-03 | Partial | 2 × 750 TL + 500 TL işçilik, %10 indirimle 1.800 TL; %31 indirim reddedildi; müşteri bir teklifi onayladı, ayrı bir teklifi reddetti. | Onaysız tamir başlatma için ayrı olumsuz yürütme tamamlanmadı. |
| TC-A-04 | Partial | 2 adet parçayla stok 5'ten 3'e düştü; stok 1 iken 2 adet kullanım reddedildi (stok 1 kaldı); müşteri kendi servisini açtı. | Terminal kayıt, ikinci müşterinin kayıt izolasyonu ve sunucu yeniden başlatma testi açık. |
| TC-A-05 | Partial | Ödenmeden teslim HTTP 409 ile engellendi; 1.800 TL sentetik ödemeden sonra teslim tamamlandı; ret sonrası tamirsiz iade durumu görüldü. | Tamiri süren serviste teslim düğmesi görünmedi; terminal kilidi, iade sonrası gelir değişimi ve tamir sırasında sunucu reddi doğrulanmadı. |
| TC-A-06 | Partial (stok adımı Pass) | PRD-04 manuel ve AI aramasında "Elenenler"de: "Stok yetersiz (stok 1, gereken 2)". | Diğer donanım ve karşılaştırma alt adımları kapatılmadı. |
| TC-A-07 | Partial | Bellek filtresi 7 benzer kayıt gösterdi; boş yazılım/masaüstü filtresinde veri yetersizliği uyarısı görüldü. | Kontrollü üç kayıtla beklenen ortalama, AI kesintisi ve zaman aşımı açık. |
| TC-A-08 | Partial | Yönetici istatistikleri açtı, müşteri erişemedi; sentetik ürün/cihaz katalogda yer aldı; eksik RAM bilgisiyle arama "Emin değilim" gösterdi. | Teslim ve iade örnekleriyle kontrollü gelir/sayaç karşılaştırması açık. |

**Açık gözlem:** Donanım aramasında "Yalnız stokta olanlar" kutusu hâlâ görünüyor; işveren "kutu kaldırma iddiası açık" olarak kaydetti. Kutu işaretlenmeden yapılan aramada stok kuralı uygulandı. Bug_Report'ta DEF-06 (Düşük, Open).

**FR-14 / AC-10.3 yorumu:** İşveren tarafından uygun bulundu ("AC-10.3 yorumunu uygun buluyoruz" — `kanit/Isveren_Mesaji_12.12.2026.txt`). Yorum: stoğu gereken adetten az ürün "Uygun" önerilmez.

**Genel karar:** **Koşullu Kabul** (işverenin yazılı mesajı, `kanit/Isveren_Mesaji_12.12.2026.txt`). Mesaj, ek testlerde müşteri teklif onayı/reddi, ödeme sonrası teslim ve ödemesiz teslimin engellenmesinin doğrulandığını belirtir.

> Not: Test paketindeki "Nihai kabul açık" ifadesi (`Teknik_Servis_UAT_Ek_Test_Sonuclari.pdf`) daha eski bir ifadedir; işverenin sonraki yazılı mesajıyla güncellenmiştir.

**b3670df teyidi:** Ekibimiz 12.12.2026 tarihinde `git rev-parse` (HEAD `a31d7f9`) ve `git diff --stat b3670df HEAD` ile doğruladı: aradaki fark yalnız doküman/Excel dosyaları, `03_Application` altında fark yok. Teyit işverene iletildi (12.12.2026).

**Açık kalanlar:** AI kesintisi/zaman aşımı, yeniden başlatma kalıcılığı, teslim/iade gelir sayaçları, onaysız tamir başlatma negatif testi, terminal kilidi. İşverenle ortak test zamanı belirlenecek.
