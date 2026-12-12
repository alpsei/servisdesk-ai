# Hata Raporu

**Proje:** Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi
**Hazırlayan (QA):** Rabia Kayıkcı
**Tarih:** 11.12.2026
**Test edilen sürüm:** `feat/final-fixes` dalı (PR #6), commit `c2e4cc9`

## 1. Özet

| Şiddet | Adet |
|---|---|
| Kritik | 0 |
| Yüksek | 0 |
| Orta | 1 |
| Düşük | 3 |
| **Toplam** | **4** |

Hatalar 11.12.2026 tarihli manuel keşif testinde bulunmuştur (ayrıntı: `05_Dynamic_Testing/Test_Yurutme_Raporu.md`). Her hata GitHub Issues'a ayrı kayıt olarak açılmıştır (#7–#10).

| ID | Başlık | Şiddet | İlgili | Durum | GitHub Issue |
|---|---|---|---|---|---|
| DEF-01 | Telefon alanı rakam içermeyen değeri kabul ediyor | Orta | FR-02, FR-20 | Açık | [#7](https://github.com/alpsei/servisdesk-ai/issues/7) |
| DEF-02 | Durum geçmişindeki saat UTC olarak gösteriliyor | Düşük | FR-05, NFR-06 | Açık | [#8](https://github.com/alpsei/servisdesk-ai/issues/8) |
| DEF-03 | Boş ürün koduyla teklifte anlamsız hata mesajı | Düşük | FR-20 | Açık | [#9](https://github.com/alpsei/servisdesk-ai/issues/9) |
| DEF-04 | Teklif formunda hata sonrası girilen değerler siliniyor | Düşük | NFR-06 | Açık | [#10](https://github.com/alpsei/servisdesk-ai/issues/10) |

## 2. Hata kayıtları

### DEF-01: Telefon alanı rakam içermeyen değeri kabul ediyor

- **GitHub Issue:** #7
- **Şiddet:** Orta. Müşteriye ulaşılamayan, geçersiz iletişim bilgili kayıt oluşabilir. Veri bütünlüğü sorunu.
- **İlgili:** FR-02 (müşteri kaydı: telefon), FR-20 (geçersiz girdi açıklayıcı hatayla reddedilir)
- **Ön koşul:** Yönetici hesabıyla giriş yapılmış.
- **Adımlar:**
  1. `/services/new` sayfasını aç.
  2. Telefon alanına `-------` (7 tire), diğer alanlara geçerli değerler yaz.
  3. Kaydet.
- **Beklenen:** "Telefon geçerli biçimde olmalı" hatası; kayıt oluşmaz.
- **Gerçekleşen:** Kayıt `SRV-20261211-00001` numarasıyla oluştu. Servis ayrıntısında müşteri "Deneme Test · -------" olarak görünüyor.
- **Kanıt:** `05_Dynamic_Testing/kanit/MT-01_telefon_tire_kabul.png`
- **Muhtemel neden:** `03_Application/src/app/services/service_flow.py` içindeki telefon deseni (`_PHONE`) yalnız rakam, boşluk, parantez ve tireden oluşan 7-20 karakter istiyor, en az bir rakam şartı koymuyor.

### DEF-02: Durum geçmişindeki saat UTC olarak gösteriliyor

- **GitHub Issue:** #8
- **Şiddet:** Düşük. İşlevi bozmuyor, ancak kullanıcıyı yanıltabilir.
- **İlgili:** FR-05 (durum kaydı), NFR-06 (kullanılabilirlik)
- **Adımlar:**
  1. Yeni servis kaydı aç (yerel saat 23:05).
  2. Servis ayrıntısındaki "Durum geçmişi" tablosuna bak.
- **Beklenen:** Saat Türkiye saatiyle (23:05) ve okunur biçimde gösterilir.
- **Gerçekleşen:** `2026-12-11T20:05:41+00:00` gösteriliyor: UTC saat, ham ISO biçiminde. Aynı biçim müşteri ekranında da var.
- **Kanıt:** `05_Dynamic_Testing/kanit/MT-01b_durum_gecmisi_utc_saat.png`, `MT-06_onaysiz_tamir_engeli.png` (görev çubuğunda yerel saat görünür)

### DEF-03: Boş ürün koduyla teklifte anlamsız hata mesajı

- **GitHub Issue:** #9
- **Şiddet:** Düşük
- **İlgili:** FR-20 (açıklayıcı hata mesajı)
- **Adımlar:**
  1. "Arıza inceleniyor" durumundaki serviste "Teklif hazırla" formunu aç.
  2. Ürün kodu kutusunu boş bırak (kutudaki gri `PRD-01` yalnız örnek metindir), adet kutusuna `1` yaz.
  3. Gönder.
- **Beklenen:** "Ürün kodu zorunludur" gibi açık bir mesaj.
- **Gerçekleşen:** Sonu boş "Ürün bulunamadı:" mesajı.
- **Kanıt:** `05_Dynamic_Testing/kanit/MT-03_bos_urun_kodu_mesaji.png`
- **Not:** Kutudaki gri örnek metnin dolu bir değer gibi görünmesi kullanıcıyı bu hataya yönlendiriyor.

### DEF-04: Teklif formunda hata sonrası girilen değerler siliniyor

- **GitHub Issue:** #10
- **Şiddet:** Düşük
- **İlgili:** NFR-06 (kullanılabilirlik)
- **Adımlar:**
  1. Teklif formunda ürün kodu `PRD-01`, adet `1`, işçilik `500`, indirim `31` gir.
  2. Gönder.
- **Beklenen:** Hata mesajıyla birlikte girilen değerler formda kalır, kullanıcı yalnız hatalı alanı düzeltir.
- **Gerçekleşen:** "İndirim %0 ile %30 arasında olmalı." mesajı doğru, ancak tüm alanlar boşaldı ve kullanıcı her şeyi yeniden yazmak zorunda kaldı.
- **Kanıt:** `05_Dynamic_Testing/kanit/MT-04_indirim_yuzde31_red.png`, `MT-03_bos_urun_kodu_mesaji.png`

## 3. Hata bulunmayan alanlar

Aşağıdaki kurallar denenmiş ve doğru çalıştığı görülmüştür: indirim sınırı (BR-03), teklif hesabı (FR-06), onaysız tamir engeli (BR-04), ödemesiz teslim engeli (BR-06), fazla ödeme reddi, müşteri yetki sınırları (NFR-03), ilk girişte parola değişimi (FR-01), AI aramada prompt injection ve kişisel veri isteklerinin reddi (BR-15).

## 4. Hata yaşam döngüsü

Açık → Düzeltildi (geliştirici, Alper Serin) → Yeniden test (QA, Rabia Kayıkcı) → Kapalı. Düzeltilen hatalar v1.1 regresyon testinde yeniden denenir ve sonucu bu dosyaya işlenir.
