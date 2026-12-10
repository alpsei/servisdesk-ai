# Başlangıç (seed) verisi dağılım şartları

Bu belge, uygulamanın başlangıç verisinin **asgari miktarını ve test edilebilirliği sağlayan çeşitliliğini** tanımlar. Gerçek veri değildir; seed paketi bu şartları karşılayacak biçimde hazırlanacaktır. Şartlar karşılandıktan sonra sayılar bu belgeye değil, test raporlarına gerçek değerleriyle yazılır.

## Genel kurallar
- Teknik özellikler **üretici kaynaklarına** dayandırılır; her cihaz ve ürün satırında kaynak adresi (`source_url`) ve kaynak notu (`source_note`) bulunur. Doğrulanamayan alan `null` bırakılır, tahmin yazılmaz.
- Müşteri ve servis verisi **sentetiktir**. Gerçek kişisel veri, gerçek parola ve API anahtarı depoya girmez.
- Test hesaplarının parolaları seed çalıştırılırken **üretilir**; depoya yazılmaz, yerelde ignore edilen bir dosyaya çıkarılır. UAT grubuna hesaplar ayrı kanaldan iletilir.
- Otomatik birim ve entegrasyon testleri seed'e bağımlı değildir; kendi küçük, elle kurulmuş fikstürlerini kullanır. Seed'e bağımlı olanlar yalnızca sistem, AI ve performans testleridir.

## Asgari miktarlar

| Veri | Asgari | Not |
|---|---|---|
| Bilgisayar/anakart (cihaz) modeli | 10 | Farklı uyumluluk durumları |
| Donanım ve yedek parça (ürün) | 40 | Farklı fiyat ve stok; dört kategori (RAM, SSD, CPU, GPU) |
| Geçmiş servis kaydı | 50 | Anonim, tamamlanmış |
| Rol bazlı test hesabı | 20 | Yönetici, teknisyen, müşteri |

## Dağılım şartları

### Cihaz modeli (≥ 10)
- ≥ 2 adet **DDR4 SO-DIMM** dizüstü; bunlardan biri **2 boş yuvalı, azami 32 GB** (2 × 16 GB senaryosu için).
- ≥ 2 adet **DDR5** cihaz.
- ≥ 1 adet **masaüstü/anakart**: soket, chipset, üretici destek listesi ve gerekli BIOS bilgisi dolu.
- ≥ 1 adet **eksik verili** cihaz (boş yuva sayısı veya kurulu bellek `null`) → *belirsiz* kararı için.
- ≥ 1 adet **GPU yükseltilemez** dizüstü.
- ≥ 1 adet **masaüstü GPU'ya uygun** cihaz (PSU kapasitesi, konnektör ve kasa boşluğu dolu).
- **SATA-only** ve **NVMe destekli** cihazlar (her ikisi de bulunmalı).

### Ürün (≥ 40)
- **RAM ≥ 12:** DDR4/DDR5 × DIMM/SO-DIMM × 8/16/32 GB kombinasyonları; farklı hızlar.
- **SSD ≥ 10:** SATA 2.5″, M.2 SATA ve M.2 NVMe; farklı anahtar tipleri ve kapasiteler.
- **CPU ≥ 8:** farklı soket/chipset; en az biri belirli bir BIOS sürümü gerektirir.
- **GPU ≥ 6:** farklı kart uzunluğu ve güç gereksinimi.
- **Diğer ≥ 4.**
- **Stok çeşitleri:** 0, 1, 2, 5 ve ≥ 10 adetlik ürünler.
- **Bütçe sınır verisi:** toplamı tam **5.000,00 TL** ve tam **5.001,00 TL** olan uyumlu kombinasyon çiftleri.
- Bazı alanlar **bilinçli olarak `null`** bırakılır (belirsiz kararı testleri için).

### Geçmiş servis kaydı (≥ 50)
- Durumu *Teslim edildi*; anonim ve sentetik (`is_synthetic` işaretli).
- En az bir arıza türünde **tam 3 dolu kayıt:** ücretler 1000 / 1500 / 2000 TL; süreler 1 / 2 / 3 gün (ortalama 1.500 TL ve 2 gün).
- Bir arıza türünde **2 kayıt**; bir arıza türünde **0 kayıt**.
- Bazı kayıtlarda maliyet veya süre **boş** (analizden hariç tutma testi).
- Bazı kayıtlar *Tamirsiz iade edildi* durumunda (analize girmemeli).

### Hesap (≥ 20)
- 1–2 yönetici, 4–5 teknisyen, ≥ 13 müşteri.
- Sahiplik testleri için en az iki müşterinin kendi servis kayıtları bulunur.
- Bir müşteri geçici parolayla (parolasını henüz değiştirmemiş) başlar; bir müşterinin bekleyen teklifi vardır (kullanılabilirlik görev 2 için).

## Performans testi için ek veri
Yük testi öncesi, seed'e ek müşteri ve servis kaydı üretilebilir. Üretilen kayıt sayısı test raporuna gerçek değeriyle yazılır.
