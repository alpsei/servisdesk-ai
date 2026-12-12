# Başlangıç (seed) verisi dağılım şartları

**Kaynak:** `Teknik_Veri_Toplama.xlsx` (bu klasörde). Cihaz ve ürün teknik verisi bu tabloda toplanmıştır; seed yükleyicisi bu tablodan dönüştürülen veriyi okur. Bu belge, tablodaki dağılımı ve testlerin dayandığı çeşitliliği özetler. Tablodaki değerler bu belgede kopyalanmaz; tablo geçerlidir.

Gerçek veri değildir: müşteri, servis ve hesap verisi **sentetiktir**; fiyat ve stok, sınır değer testleri için seçilmiştir. Teknik özellikler üretici sayfalarından okunmuştur ve her satırda kaynak bağlantısı bulunur.

## Genel kurallar
- Her cihaz ve ürün satırında kaynak bağlantısı (`source_url`) bulunur. Doğrulanamayan alan `NULL` bırakılır (bilinmiyor); özelliğin cihazda bulunmaması `yok` ile ayrıca gösterilir. Tahmin yazılmaz.
- Test yapılandırması alanları (`cfg_*`, `bios_version_installed`) sentetiktir.
- Kimlikler iki hanelidir: ürünler `PRD-01…PRD-40`, cihazlar `DEV-01…DEV-10`.
- Fiyat tabloda TL (en fazla 2 ondalık); uygulamada tamsayı kuruş olarak saklanır.
- Gerçek kişisel veri, gerçek parola ve API anahtarı depoya girmez. Test hesaplarının parolaları seed çalıştırılırken **üretilir**, depoya yazılmaz; UAT grubuna hesaplar ayrı kanaldan iletilir.
- Otomatik birim ve entegrasyon testleri seed'e bağımlı değildir; kendi küçük, elle kurulmuş fikstürlerini kullanır. Seed'e bağımlı olanlar yalnızca sistem, AI ve performans testleridir.

## Miktarlar

| Veri | Miktar | Not |
|---|---|---|
| Cihaz modeli | **10** | 7 dizüstü, 3 masaüstü |
| Ürün | **40** | **RAM 14 · SSD 12 · CPU 7 · GPU 7**; başka kategori yok |
| Geçmiş servis kaydı | **50** | Anonim, sentetik; tabloda yok, seed betiği sabit rastgele tohumla üretir |
| Rol bazlı test hesabı | **20** | Seed anında üretilir; tabloda yok |

## Cihazlar (10) — tabloya göre
- **DEV-01** dizüstü: DDR4 SO-DIMM, 2 yuva, azami 32 GB; test yapılandırması 2 boş yuva (ana RAM senaryosu). Depolama yuvasının biçimi ve M.2 anahtarı bilinmiyor (`NULL`).
- **DEV-02** dizüstü: DDR5 SO-DIMM, 2 yuva, azami 32 GB; bir yuva dolu.
- **DEV-03** dizüstü: DDR5 SO-DIMM, azami 64 GB; farklı frekans (belgelenmiş hız profili) senaryosu için.
- **DEV-04** dizüstü: yalnız SATA 2.5″ depolama; DDR3.
- **DEV-05** dizüstü: bellek tamamen lehimli (yuva 0); yükseltme yok.
- **DEV-06** masaüstü: LGA1700 soketli; kurulu BIOS sentetik olarak 1205; güç kaynağı 750 W (8-pin ×3 + 12V-2x6 ×1), kasa 410 mm. CPU ve GPU uyumlu senaryoları.
- **DEV-07** masaüstü: AM5 soketli; kurulu BIOS bilinmiyor (`NULL`); soket uyumsuzluğu senaryosu.
- **DEV-08** masaüstü: LGA1700 soketli; 450 W güç kaynağı (yalnız 8-pin ×2), 350 mm kasa; GPU uyumsuzluk senaryosu.
- **DEV-09** dizüstü: yalnız M.2 2242 NVMe yuvaları; 8 GB lehimli + 1 SO-DIMM yuvası; biçim ve arayüz uyumsuzluğu senaryosu.
- **DEV-10** dizüstü: **bilerek eksik** (lehimli bellek ve takılı bellek bilgisi `NULL`) → *belirsiz* kararı için.

## Ürünler (40) — kategori dağılımı
- **RAM — 14 ürün (PRD-01…14):** DDR4 ve DDR5; SO-DIMM ve DIMM; 8, 16 ve 32 GB modüller; bir **kit** ürünü (2 × 16 GB, stok ve fiyat paket cinsinden); bir **bilerek eksik** ürün (kapasite `NULL`).
- **SSD — 12 ürün (PRD-15…26):** SATA 2.5″, M.2 SATA ve M.2 NVMe (2230, 2242, 2280); PCIe 3/4/5 nesilleri (PCIe nesli ve M.2 anahtarı çoğunlukla opsiyonel/`NULL`).
- **CPU — 7 ürün (PRD-27…33):** LGA1700, AM5, AM4 ve LGA1851 soketleri; BIOS sürümü gerektirenler.
- **GPU — 7 ürün (PRD-34…40):** kart uzunluğu, güç konnektörü ve önerilen güç kaynağı değişken; biri güç konnektörü `NULL` (belirsiz kararı için).
- **Stok çeşitleri (tabloya göre sayım):** stok 0 olan 3 ürün, stok 1 olan 3 ürün, stok 2 olan 10 ürün; diğerleri 3–8 adet.
- **Bütçe sınırı verisi:** PRD-01 × 2 = 5.000,00 TL ve PRD-03 × 2 = 5.001,00 TL (bütçe sınırı: eşit kabul, aşan red); PRD-04 stok 1 (yetersiz stok senaryosu).
- Bazı alanlar bilinçli olarak `NULL` bırakılmıştır.

## CPU destek listesi
Masaüstü cihazlar için, anakartın CPU destek listesinde bulunan her (cihaz, işlemci) çifti için bir satır vardır; gerekli en düşük BIOS sürümü listede yoksa `NULL`. **Listede olmayan işlemci uyumsuz sayıldığı için** her masaüstü cihazın listesi eksiksiz olmalıdır. Tablodaki satır sayısı (DEV-06: 3, DEV-07: 2, DEV-08: 3; toplam 8) test raporunda gerçek değeriyle yazılır.

## Geçmiş servis kaydı (50)
- Durumu *Teslim edildi*; anonim ve sentetik (`is_synthetic` işaretli).
- En az bir arıza türünde **tam 3 dolu kayıt:** ücretler 1000 / 1500 / 2000 TL; süreler 1 / 2 / 3 gün (ortalama 1.500 TL ve 2 gün).
- Bir arıza türünde **2 kayıt**; bir arıza türünde **0 kayıt**.
- Bazı kayıtlarda maliyet veya süre **boş** (analizden hariç tutma testi).
- Bazı kayıtlar *Tamirsiz iade edildi* durumunda (analize girmemeli).

## Hesap (20)
- 1–2 yönetici, 4–5 teknisyen, ≥ 13 müşteri.
- Sahiplik testleri için en az iki müşterinin kendi servis kayıtları bulunur.
- Bir müşteri geçici parolayla (parolasını henüz değiştirmemiş) başlar; bir müşterinin bekleyen teklifi vardır (kullanılabilirlik görev 2 için).

## Performans testi için ek veri
Yük testi öncesi, seed'e ek müşteri ve servis kaydı üretilebilir. Üretilen kayıt sayısı test raporuna gerçek değeriyle yazılır.
