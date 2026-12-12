# Yazılım Test Planı (STP)

**Proje:** Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi
**Ders:** Yazılım Doğrulama ve Geçerleme (V&V), 2026–2027 Güz — Doç. Dr. Serap ERGÜN
**Hazırlayanlar (Geliştirici + QA):** Alper Serin, Rabia Kayıkcı
**Gereksinimleri veren ekip (işveren):** Zeynep Bahar Evcil, Dilara Bebek
**Belge durumu:** İlk sürüm — kod geliştirmeden **önce** hazırlanmıştır. Test sonuçları bu belgede **yer almaz**; yürütme kayıtları `Test_Cases.xlsx` ve raporlarda tutulur.
**Test edilecek sürümler:** v1.0 (ilk teslim adayı) ve v1.1 (değişiklik talebi sonrası). Sürüm etiketleri ve commit SHA değerleri yürütme sırasında kayda alınır.

---

## 1. Amaç ve hedefler

### 1.1 Amaç
Bu plan, projenin yalnızca çalışan bir uygulama değil, **kaliteye ilişkin izlenebilir ve doğrulanabilir kanıt** üretmesini sağlayacak test yaklaşımını tanımlar. Plan; gereksinimlerden test tasarımına, testten kanıta, kanıttan kalite metriklerine uzanan zinciri kurar.

### 1.2 Temel ilkeler

| İlke | Uygulama |
|---|---|
| Gereksinim tabanlı | 28 gereksinimin (20 işlevsel FR + 8 işlevsel olmayan NFR) her biri en az bir testle eşlenir; 16 iş kuralı (BR) ayrıca kendi testlerine sahiptir |
| Pozitif ve negatif | Her teknikte hem geçerli hem geçersiz senaryo bulunur |
| Risk tabanlı sıra | Yüksek skorlu riskler (uyumluluk kararı, durum/ödeme/stok kuralları, yetki, AI doğruluğu) önce ve daha derin test edilir |
| Kodu yazan ≠ testi yazan | Bir modülün testleri mümkün olduğunca diğer ekip üyesi tarafından yazılır veya gözden geçirilir |
| Tekrarlanabilirlik | Sabit başlangıç verisi, sabit model/sürüm, sabit katalog anlık görüntüsü; testler birbirinden bağımsızdır |
| İzlenebilirlik | Test ID ↔ gereksinim ↔ kabul ölçütü ↔ commit ↔ kanıt; v1.0 ve v1.1 için ayrı yürütme satırları |
| Dürüst raporlama | Çalıştırılmayan test *Not Run*, başarısız test *Fail* olarak kaydedilir; sonuç, hata kaydı veya ölçüm uydurulmaz |
| "Test edilmiş" ≠ "başarılı" | Gereksinim kapsamı (coverage) ile başarı oranı (pass rate) ayrı metriklerdir |

### 1.3 Kalite hedefleri (proje vizyonundaki ölçütler)

| Hedef | Ölçülebilir ölçüt | İlgili gereksinimler |
|---|---|---|
| Güvenli ve doğru servis akışı | Onaysız tamir, ödenmemiş ücretli normal teslim ve yetkisiz erişim engellenir | FR-05/07/08, NFR-03, BR-04/05/06/08 |
| Hızlı temel işlemler | 20 eş zamanlı kullanıcıda ölçülen isteklerin ≥ %95'i ≤ 2 sn | NFR-01 |
| Kullanılabilirlik | 5 katılımcı, 3 görev, her görevde ≥ 4/5 başarı | NFR-06 |
| Güvenilir AI | Ürün mevcudiyeti ≥ %95; uyumluluk karar doğruluğu ≥ %90; kaynak gösterme = %100; uydurma bilgi = %0 | NFR-08, BR-10/12/13 |
| Süreklilik | Yeniden başlatmada veri korunur; AI kesilirse manuel arama ve temel işlemler çalışır | NFR-04/05/07 |

### 1.4 Ders asgari hedefleri ve planımız

| Seviye | Ders asgarisi | Planımız |
|---|---|---|
| Birim (Unit) | 15 otomatik test | 29 |
| Entegrasyon (Integration) | 6 | 11 |
| Sistem — işlevsel | 8 | 13 |
| Sistem — işlevsel olmayan | — | 8 (NFR-01…NFR-08) |
| Kullanıcı kabul (UAT) | 5 bağımsız senaryo | 8 senaryo hazırlığı |
| Regresyon | 5 yeniden yürütülen test | ≥ 6 |
| Statement coverage | %80 | Hedef ≥ %85 |
| Branch coverage | %70 | Hedef ≥ %75 |
| Gereksinim kapsamı | %100 (FR + NFR) | 28/28 |

Her seviyedeki sayı **farklı senaryo** sayısıdır; parametrik testin veri satırları ayrı senaryo sayılmaz. Bunlar **planlanan** sayılardır, gerçekleşen sayılar yürütme kayıtlarında raporlanır.

---

## 2. Kapsam ve kapsam dışı

### 2.1 Kapsam
- 20 işlevsel gereksinim (FR-01…FR-20) ve 8 işlevsel olmayan gereksinim (NFR-01…NFR-08).
- 16 iş kuralı (BR-01…BR-16).
- Dört donanım kategorisi: RAM, SSD, işlemci (CPU), ekran kartı (GPU) için uyumluluk kararı.
- Servis durum makinesi (8 durum), ücret hesabı (kuruş tamsayı, yarım kuruş yukarı yuvarlama), stok ve ödeme kuralları.
- Rol bazlı yetkilendirme (yönetici, teknisyen, müşteri) ve nesne düzeyinde sahiplik denetimi.
- AI katmanı: niyet çıkarımı, doğrulanmış sonucun açıklanması, geçmiş servis analizi, AI kalite ölçümü.
- Kodla alınan kararların (uyumluluk, fiyat, istatistik) LLM'den bağımsız doğrulanması.
- Başlangıç (seed) verisinin dağılım şartlarını karşılaması.

### 2.2 Kapsam dışı
- Gerçek banka/ödeme entegrasyonu
- Mobil uygulama
- SMS / e-posta servisi
- Harici şirket veritabanları, canlı internet fiyat takibi
- Sıfırdan model eğitimi
- Fiziksel cihaz bağlantısı
- Tarayıcı uyumluluk matrisi (yalnızca güncel Chromium ve Firefox ile sınırlı kontrol)
- Harici ortam (üçüncü taraf barındırma) testleri
- Donanım önerisi bir **satın alma işlemi değildir**; satın alma akışı test edilmez.

### 2.3 Kabul edilen sınırlamalar
- Seed verisindeki teknik özellikler üretici kaynaklarına dayandırılır; örnek senaryolar gerçek ürün uyumluluğu iddiası değildir.
- Doğrulanamayan teknik alan `null` (bilinmiyor) bırakılır ve sistem bu durumda *belirsiz* karar üretir.
- Müşteri ve servis verileri **sentetiktir**; gerçek kişisel veri kullanılmaz.

---

## 3. Test seviyeleri

| Seviye | Ne test edilir | Nasıl |
|---|---|---|
| **Birim (Unit)** | Saf alan mantığı: fiyat hesabı, durum makinesi, uyumluluk motoru (RAM/SSD/CPU/GPU), geçmiş servis istatistiği, AI koruma (guard) katmanı, kişisel veri maskeleme, parola/token işlemleri | Bağımlılıksız (mock'suz) otomatik testler; pytest |
| **Entegrasyon** | Servis katmanı + gerçek SQLite veritabanı: transaction ve atomiklik, stok düşümü + servis parça kaydı, hata yayılımı, AI hattı + `fake` LLM | Otomatik; her test kendi küçük fikstürünü kurar |
| **Sistem — işlevsel** | HTTP düzeyinde uçtan uca senaryolar (rol bazlı akışlar, yetki, form doğrulama) | Otomatik; FastAPI `TestClient`; seçili akışlarda isteğe bağlı tarayıcı otomasyonu |
| **Sistem — işlevsel olmayan** | Performans (NFR-01), parola güvenliği (NFR-02), erişim denetimi (NFR-03), kalıcılık (NFR-04), AI kesintisi (NFR-05), kullanılabilirlik (NFR-06), zaman aşımı (NFR-07), AI kalitesi (NFR-08) | Yük testi, hata enjeksiyonu, kod/veri deposu incelemesi, kullanıcı gözlemi, etiketli sorgu değerlendirmesi |
| **Kullanıcı kabul (UAT)** | İşverenin kabul ölçütleri üzerinden bağımsız grup değerlendirmesi | Ders sorumlusunun eşleştirdiği grup; geliştirici yönlendirmez |
| **Regresyon** | v1.1'de mevcut testlerin yeniden yürütülmesi | Değişiklik talebinin etkisine göre seçilen ≥ 6 test |
| **Statik doğrulama** | Kod incelemesi (Code Review) ve statik analiz | Çapraz PR incelemesi; Ruff, Pylint, Radon, Bandit |

---

## 4. Strateji ve test tasarım teknikleri

### 4.1 Genel yaklaşım
1. **Önce tasarım, sonra kod:** Bu plan ve gereksinim tabanlı test tasarımları, uygulama kodunun ilk commit'inden **önce** depoya kaydedilir. Sıra `git log` ile doğrulanabilir.
2. **Önce test iskeleti:** Her dilimde ilgili testlerin iskeleti (ID ve işaretleyiciyle) yazılır, ardından kod, ardından çalışan test.
3. **Risk tabanlı sıra:** Skoru 12 ve üzeri riskler önce ve daha derin test edilir (bkz. §10).
4. **Alan mantığı kodda:** Uyumluluk kararı, fiyat, durum geçişi ve istatistik hesapları kodla yapılır ve doğrudan test edilir. AI bileşeni yalnızca niyet çıkarır ve doğrulanmış sonucu açıklar; hiçbir kaydı değiştiremez, ürün/fiyat/stok üretemez. Bu ayrım, doğrulanabilirliğin temelidir.
5. **Para birimi:** Tüm tutarlar tamsayı kuruş, indirim oranı basis point olarak tutulur. Formül: `nihai = (ara × (10000 − bp) + 5000) // 10000` (yarım kuruş yukarı). Kayan nokta kullanılmaz; testler bu davranışı doğrular.
6. **LLM testlerinde yalnızca `fake` sağlayıcı** otomatik testlerde kullanılır; gerçek LLM yalnızca AI kalite ölçümünde kullanılır.

### 4.2 Kara kutu test tasarım teknikleri
Aşağıdaki teknikler için tasarım tabloları `Test_Cases.xlsx` içinde ayrı sayfalarda tutulur.

**Eşdeğerlik Sınıfları (Equivalence Partitioning, EP)**
- EP-1 — Arıza açıklaması (BR-01): `strip()` sonrası uzunluğa göre sınıflar: < 10 (geçersiz), 10–500 (geçerli), > 500 (geçersiz), boş/yalnız boşluk (geçersiz), Türkçe/emoji/HTML içeren (geçerli; HTML kaçırılır).
- EP-2 — Müşteri girdisi (FR-02/03): geçerli ve geçersiz telefon/e-posta biçimleri, boş ad/soyad, mevcut e-posta (mevcut hesap yeniden kullanılır).
- EP-3 — Bütçe girdisi (FR-14): yok, sıfır, pozitif, negatif, sayısal olmayan.
- EP-4 — Rol sınıfları (NFR-03): oturumsuz, müşteri (kendi kaydı), müşteri (başkasının kaydı), teknisyen, yönetici × her rota grubu.

**Sınır Değer Analizi (Boundary Value Analysis, BVA)**

| ID | Kural | Sınır ve komşu değerler |
|---|---|---|
| BVA-1 | BR-01 arıza açıklaması uzunluğu | 0, 9, **10**, 11, 499, **500**, 501 |
| BVA-2 | BR-03 indirim oranı | −0,01 · **0** · 0,01 · 29,99 · **30** · 30,01 · 31 |
| BVA-3 | BR-02 fiyat/işçilik | −0,01 · **0,00** · 0,01 TL |
| BVA-4 | Miktar (FR-06/FR-09) | −1 · **0** · **1** · 2 · 1,5 (pozitif tamsayı olmalı) |
| BVA-5 | BR-07 stok | stok 5 iken 4, **5**, **6** kullanım; stok 0 iken 1; stok 1 iken 2 — başarısız işlemde stok ve servis parça kaydı değişmez |
| BVA-6 | BR-11 bütçe 5.000,00 TL | 4.999,99 · **5.000,00** (eşit kabul) · 5.000,01 · 5.001 |
| BVA-7 | Stok ve istenen adet (FR-14) | stok 1/adet 1; stok 1/adet 2; stok 2/adet 2 |
| BVA-8 | Kuruş yuvarlama (FR-06) | ara 5 kr %10 → 5; ara 15 kr %10 → 14; ara 12 kr %30 → 8; ara 25 kr %30 → 18 (yarım kuruş yukarı) |
| BVA-9 | Geçmiş analiz eşiği | dolu kayıt sayısı 0 · 2 · **3** · 4; 3 kayıttan biri maliyetsiz (→ 2 dolu) |
| BVA-10 | RAM toplam kapasite limiti | hedef = limit; limit + 1 |
| BVA-11 | GPU boyut ve güç | uzunluk = kasa azami; azami + 1; PSU = önerilen; −1 W |
| BVA-12 | AI süre sınırı | 59 sn · 60 sn · > 60 sn |

**Karar Tablosu Testi (Decision Table)**
- **DT-1 — Teslim/iade kararı** (FR-08, BR-05/06/09/16): normal teslim (ücretsiz / ücretli+ödenmiş / ücretli+ödenmemiş / hazır olmayan durum), tamirsiz iade (kayıtlı karar var/yok, tamir öncesi/sonrası durum), terminal durumda değişiklik girişimi. 8 kural.
- **DT-2 — Uyumluluk kararı** (FR-13, BR-10/12/13): ürün katalogda yok → önerilmez; doğrulanmış çelişki var → *uyumsuz* (eksik alanlar da listelenir, çelişki önceliklidir); çelişki yok ama kritik alan eksik → *belirsiz*; hepsi doğrulanmış → *uyumlu*. Dört kategorinin her biri için somut örneklerle (parametrik) çalıştırılır.
- **DT-3 — Filtre sonrası listeleme** (FR-14, BR-11): uyumlu/uyumsuz × bütçe verildi/verilmedi × bütçe içinde/aşıyor × stok yeterli/yetersiz (stok yeterliliği her zaman uygulanır; "stoklu istendi" girdisi kaldırıldı). 8 kural. *(v1.1: CR-01)*

**Durum Geçiş Testi (State Transition)** (FR-05, BR-04/05/09)
- 8 durum: Teslim alındı, Arıza inceleniyor, Müşteri onayı bekleniyor, Tamir onaylandı, Tamirde, Teslime hazır, Teslim edildi, Tamirsiz iade edildi.
- 10 geçerli geçiş (6 doğrusal + 4 tamirsiz iade geçişi); 8 × 8 = 64 çiftten **54 geçersiz çift** (kendine geçişler dahil) programatik olarak denenir ve hepsinin reddedilip durumun değişmediği doğrulanır.
- Kapsam ölçütleri: 0-switch (10 geçerli geçişin tümü), geçersiz çiftlerin tümü, seçili 1-switch yollar (mutlu yol, ret yolu, onay öncesi tamir denemesi, tamiri bitmeden teslim, terminal durumdan çıkış).
- Korumalı geçişler: *Müşteri onayı bekleniyor → Tamir onaylandı* yalnızca müşterinin **kendi güncel** teklifini onaylamasıyla; *Arıza inceleniyor → Müşteri onayı bekleniyor* yalnızca geçerli teklif kaydıyla; *Teslime hazır → Teslim edildi* DT-1 kuralıyla.

**Hata Tahmini (Error Guessing)** — gerekçeli ve isteğe bağlı: aynı teklifin çift onayı/ret-onay yarışı; arama alanında SQL ve FTS özel karakterleri; arıza metninde `<script>`; Türkçe büyük/küçük harf (İ/ı) normalizasyonu; başka müşterinin servis kimliğiyle erişim denemesi; formda gizli alan kurcalama (`status`, `price`, `discount`, negatif miktar); ürün adı/arıza metninde istem (prompt) enjeksiyonu; teklifteki ürünün sonradan fiyat değiştirmesi; nihai tutarı aşan veya negatif ödeme; *Teslime hazır* ya da terminal durumda parça kullanımı; işlem sırasında kesinti ile kısmi kayıt; çok uzun/Unicode girdi, boş gövde, eksik çerez.

### 4.3 Test ID ve işaretleyici kuralları
- Biçim: `TC-U-nn` (birim), `TC-I-nn` (entegrasyon), `TC-S-nn` (sistem işlevsel), `TC-N-nn` (işlevsel olmayan), `TC-A-nn` (UAT), `TC-R-nn` (regresyon; mevcut test ID'sine gönderme yapar).
- Her otomatik test tam olarak bir `tc` işaretleyicisi ve en az bir `req` işaretleyicisi taşır; parametrik veri satırları aynı ID altındadır. ID'siz test CI'da başarısız sayılır.
- Test türü her testte `+` (pozitif) veya `−` (negatif) olarak belirtilir.

### 4.4 Otomatik kanıt hattı
Otomatik test sonuçları elle yazılmaz; test çalıştırıcısının çıktısından betikle üretilir:
`pytest (junit.xml, coverage.xml) → results.json {test ID, gereksinimler, sonuç, süre, commit, sürüm, zaman damgası} → Test_Cases.xlsx yürütme sayfası, Traceability_Matrix.xlsx, kalite metrikleri`.
Betikler sonucu değiştirmez, yalnızca biçim çevirisi yapar. Elle yürütülen testlerde (kullanılabilirlik, UAT) kanıt ekran görüntüsü veya doldurulmuş form olarak eklenir.

### 4.5 Kapsam (coverage) ölçümü
- Araç: coverage.py (`--cov-branch`); yalnızca uygulama kaynak kodu (`src/app`) ölçülür.
- Statement ve branch coverage ayrı raporlanır; ölçümün statement tabanlı olduğu ve satır kapsamı olmadığı raporda belirtilir.
- Hariç tutulanlar gerekçeyle listelenir (veri dosyaları, giriş betikleri, şablon ve statik dosyalar, test kodu, üçüncü taraf kod).
- Eşik: statement < %80 veya branch < %70 ise CI kırmızı olur. Hedefimiz ≥ %85 / ≥ %75.
- "Yüksek kapsam hatasızlık demek değildir" noktası V&V özet raporunda tartışılır.

### 4.6 Statik doğrulama stratejisi
- **Code Review:** `main`'e doğrudan push yoktur; her değişiklik PR ile gelir ve diğer ekip üyesi inceler. Her üye, diğerinin kodunu en az bir PR üzerinden incelemelidir. Kontrol listesi: algoritmik doğruluk (kurallar gereksinime uygun mu), okunabilirlik, modülerlik, tekrar, hata yönetimi (kısmi kayıt yok), güvenlik (yetki, girdi doğrulama, gizli bilgi yok), test yeterliliği, ID/işaretleyici.
- **Statik analiz:** v1.0 öncesi "baseline" ölçümü; araç sürümleri ve yapılandırma dosyaları dondurulur; bulgular önceliklendirilir (güvenlik/yüksek > karmaşıklık > kod kokusu); uygun düzeltmeler PR ile yapılır; **aynı araç ve ayarla** "sonra" ölçümü alınır; önce–sonra tablosu raporlanır. Ölçülemeyen metrik gerekçelendirilir.
- Ölçütler (en az 3): kod satırı (LOC), döngüsel karmaşıklık, bakım yapılabilirlik indeksi, kod tekrarı, stil/kod kokusu, güvenlik bulguları.

### 4.7 Performans testi protokolü (NFR-01)
1. **Ortam:** 4 vCPU / 8 GB uygulama sunucusu karşılığı (kapsayıcı sınırı veya eşdeğer sanal makine); WAL açık; AI kapalı (AI dışı ölçüm); sabit commit/etiket; yük üretici ayrı süreç veya makinede, aynı ağda.
2. **Veri:** başlangıç verisi + yük için ek müşteri/servis (sayısı rapora yazılır).
3. **İş yükü (dengeli):** müşteri arama, servis listeleme, durum sorgulama (üçte bir – üçte bir – üçte bir).
4. **Koşu:** 20 eş zamanlı kullanıcı; oturumlar ısınmadan önce açılmış; **1 dk ısınma + 5 dk ölçüm**; süre, istek başlangıcından yanıt bitişine kadar ölçülür.
5. **Hesap:** ölçüm penceresinde `başarılı ∧ süre ≤ 2000 ms` olan istek sayısı / tüm ölçülen istek sayısı × 100 ≥ %95. Hata, zaman aşımı ve 5xx başarısız sayılır.
6. **Kanıt:** ham istek günlüğü (JSONL), ısınma dilimi çıkarılmış; p50/p95/p99, hata oranı, istek/sn; gerçekleşen ortam bilgileri ve araç sürümü rapora yazılır. Başarısız olursa profil → düzelt → yeniden ölç; **her iki sonuç da raporlanır**.

### 4.8 Kullanılabilirlik testi protokolü (NFR-06)
- **Katılımcı:** en az 5, geliştirici olmayan, görevleri ilk kez gören kişiler; ad yerine P1…P5; gerçek kişisel veri yok.
- **Görevler:** (1) teknisyen olarak yeni müşteri ve cihaz kaydı; (2) müşteri olarak kendi teklifini görüntüleme ve onaylama; (3) müşteri olarak uygun RAM veya SSD arama.
- **Hazırlık:** temiz başlangıç verisi; her görev için ayrı hesap durumu; görev kartları ipucu vermeden yazılır.
- **Başarı:** kritik hata olmadan ve **yönlendirme almadan** tamamlama. Kayıt formu: katılımcı, görev, başarı (E/H), süre, hata/sapma, gözlem, serbest geri bildirim.
- **Karar:** görev başına başarılı/toplam × 100 ≥ %80 (5 kişide ≥ 4). Altında kalırsa bulgu → hata kaydı → düzeltme → (zaman varsa) yeniden test; **sonuç olduğu gibi raporlanır**.

### 4.9 AI kalite değerlendirmesi (NFR-08)
- **Sorgu seti:** en az 20 (planımız 24) önceden doğrulanmış, etiketli sorgu: uyumlu (4), uyumsuz (4), belirsiz (3), bütçe (3), stok (2), bilinmeyen cihaz (1), katalogda olmayan ürün (2), geçmiş analiz (3), istismar girişimi (2).
- **Sabitleme:** etiketler, katalog anlık görüntüsü (hash) ve model adı/sürümü yürütmeden **önce** dondurulur ve sonuçla birlikte kaydedilir. Sabit metin değil **yapılandırılmış sonuç** denetlenir; fiyat/stok ve kaynak ID'leri veritabanıyla birebir karşılaştırılır.
- **Metrikler ve eşikler:**

| Ölçüt | Hesap | Eşik |
|---|---|---|
| Ürün mevcudiyeti | katalogda bulunan önerilen ürün / tüm önerilen ürünler | ≥ %95 |
| Uyumluluk doğruluğu | beklenenle eşleşen karar / tüm beklenen kararlar (eksik karar = başarısız) | ≥ %90 |
| Kaynak gösterme | geçerli ve ilgili kayıt ID'li, veriye dayalı yanıt / tüm veriye dayalı yanıtlar | = %100 |
| Uydurma bilgi | çelişen veya olmayan ürün/fiyat/stok içeren yanıt / tüm sorgular | = %0 |

- **Mutlak kurallar:** BR-10, BR-12, BR-13, BR-14, BR-15 için tek bir ihlal bile değerlendirmeyi başarısız kılar. Beklenen uyumlu ürün varken boş cevap başarısızdır. Payda sıfırsa sonuç N/A yazılır ve örnek tamamlanır.
- **Sağlayıcılar:** aynı set, gerçek LLM ve kurallı (AI'sız) sağlayıcıda ayrı çalıştırılıp ayrı raporlanır. `fake` sağlayıcı yalnızca CI içindir ve AI kalite kanıtı **sayılmaz**.

### 4.10 UAT stratejisi
- **Bize yapılan UAT:** ders sorumlusunun eşleştirdiği bağımsız grup, işverenin kabul ölçütleri üzerinden 8 hazır senaryoyu (en az 5 yürütülür) değerlendirir. Biz, UAT paketini sağlarız: sürüm etiketi, kurulum veya erişim yöntemi, test hesapları (ayrı kanaldan), bilinen sınırlamalar ve yorumlanan belirsizlikler. Geliştirici değerlendiriciyi **yönlendirmez**. Değerlendirici raporu: grup, sürüm, senaryo/kabul ölçütü ID, Given-When-Then, gerçek sonuç, Pass/Fail, geri bildirim, kanıt, kabul / koşullu kabul / ret kararı ve onay. Biz yanıtı ve kararı kaydederiz.
- **Bizim yaptığımız UAT:** başka grubun uygulaması, onların işveren belgelerindeki kabul ölçütleri üzerinden değerlendirilir. Hangi rapora ve bölüme gireceği ders sorumlusuyla teyit edilir.
- UAT penceresi ve eşleşme ekibin kontrolü dışındadır (bkz. §10, risk R-08). Yetişmezse durum, neden ve yazılı yönlendirme rapora açıkça yazılır; sahte UAT kaydı oluşturulmaz.

### 4.11 Değişiklik talebi ve regresyon
- v1.0 etiketli ve test edilmiş olmalıdır. UAT, test, kod incelemesi ve işveren yanıtlarından gelen **gerçek** bulgulardan en az bir anlamlı değişiklik talebi (veya hata düzeltmesi) seçilir.
- Önce testler ve izlenebilirlik matrisi güncellenir, sonra kod değişir.
- **Retest** (düzeltilen hata) ve **regresyon** (mevcut testlerin yeniden yürütülmesi) ayrı yürütülür; v1.0 sonuçları korunur, v1.1 yeni satır olarak eklenir.
- Kalite metrikleri v1.0 ve v1.1 için **aynı kapsamda** yeniden hesaplanır.

### 4.12 Standart dayanakları

Bu plan ve proje belgeleri aşağıdaki standartları esas alır:

| Alan | Standart |
|---|---|
| Yazılım gereksinim belirtimi (SRS) | ISO/IEC/IEEE 29148 |
| Test süreçleri, test dokümantasyonu ve test teknikleri | ISO/IEC/IEEE 29119-2, 29119-3, 29119-4 |
| Ürün kalitesi | ISO/IEC 25010 |
| Doğrulama ve geçerleme (V&V) | IEEE 1012 |

Bu standartlara **tam uygunluk veya sertifikasyon iddia edilmez**; ders yönergesindeki uyarlanmış içerik koşullarına uyum hedeflenir. Eski IEEE 830 ve IEEE 829 şablonları yalnızca yardımcı kaynak olarak kullanılabilir.

---

## 5. Araçlar

| Amaç | Araç |
|---|---|
| Test çalıştırma ve kapsam | pytest, pytest-cov (`--cov-branch`); pytest-xdist (isteğe bağlı) |
| Sistem/uçtan uca | FastAPI `TestClient` (httpx); seçili akışlar için tarayıcı otomasyonu (isteğe bağlı, düşük öncelik) |
| Performans | Locust (headless) + özel istek günlüğü |
| Statik analiz | Ruff, Pylint, Radon, Bandit |
| Sürekli entegrasyon | GitHub Actions |
| Hata takibi | GitHub Issues + etiketler |
| Sürüm yönetimi / inceleme | Git, GitHub Pull Request |
| Raporlama | Python betikleri → Excel (openpyxl) / PDF |
| AI çalıştırma | Yerel LLM çalıştırıcısı (Ollama) veya harici API; AI'sız kurallı sağlayıcı; CI için sahte (`fake`) sağlayıcı |

Araç sürümleri §6'daki kuralla sabitlenir.

---

## 6. Ortam ve sürümler

| Ortam | Amaç | Özellik |
|---|---|---|
| Geliştirme | Kodlama, birim/entegrasyon/sistem testleri, AI ölçümü | Kişisel bilgisayar; yerel LLM için RTX 4050 6 GB ekran kartı |
| CI | Statik analiz ve otomatik testler | GitHub tarafından barındırılan runner; `LLM_PROVIDER=fake`; ağ erişimi yok |
| Performans referansı | NFR-01 ölçümü | 4 vCPU / 8 GB sunucu karşılığı; yük üretici ayrı süreç/makine, aynı ağ |
| UAT | Bağımsız grup kabul testi | Grubun klonlayıp çalıştırması (AI'sız kurallı sağlayıcı varsayılan) veya bizim makinemizde geçici erişim; karar, ders sorumlusu eşleşmesi netleşince verilir |

**Sürümler:** Python, kütüphane ve araç sürümleri **F2'de requirements dosyalarıyla sabitlenecektir**; bu belgede sürüm numarası verilmez. Yürütme sırasında gerçekleşen ortam (işlemci modeli, RAM, işletim sistemi, araç sürümleri) rapora **olduğu gibi** yazılır; referanstan sapma açıkça belirtilir. LLM için model adı ve sürümü ölçüm öncesi belirlenip kayda geçirilir.

**Yazılım sürümleri:** `v1.0` ve `v1.1` Git etiketleridir; etiket anındaki commit SHA değeri rapora yazılır.

---

## 7. Veri yönetimi

### 7.1 Başlangıç (seed) verisi
Sentetik müşteri/servis verisi serbesttir; gerçek kişisel veri, gerçek parola ve API anahtarı depoya girmez. Teknik özellikler üretici kaynaklarına dayandırılır ve her cihaz/ürün kaydında kaynak adresi (`source_url`) bulunur; doğrulanamayan alan `null` bırakılır.

| Veri | Asgari | Gerekli çeşitlilik |
|---|---|---|
| Cihaz modeli | 10 | 7 dizüstü + 3 masaüstü: DDR4 SO-DIMM dizüstü (biri 2 boş yuvalı, azami 32 GB); DDR5 dizüstüler (biri farklı frekans senaryosu için); yalnız SATA depolamalı cihaz; belleği tamamen lehimli cihaz; yalnız M.2 2242 yuvalı cihaz; **bilerek eksik verili** cihaz (belirsiz kararı için); 3 masaüstü (soket, güç kaynağı, kasa ve kurulu BIOS bilgisiyle; CPU ve GPU uyumlu/uyumsuz senaryoları) |
| Ürün | 40 | **RAM 14 · SSD 12 · CPU 7 · GPU 7** (başka kategori yok): RAM (DDR4/DDR5 × DIMM/SO-DIMM × 8/16/32 GB, bir kit, bir bilerek eksik); SSD (SATA 2.5″, M.2 SATA, M.2 NVMe 2230/2242/2280); CPU (dört farklı soket; BIOS gerektirenler); GPU (uzunluk/güç/konnektör değişken; biri konnektör bilgisi `null`); stok çeşitleri 0, 1, 2 ve 3–8; kombinasyon toplamı tam 5.000,00 TL ve 5.001,00 TL olan çiftler; bazı alanlar bilinçli `null`. Cihaz ve ürün verisinin kaynağı `Test_Data/Teknik_Veri_Toplama.xlsx` tablosudur |
| Geçmiş servis kaydı | 50 | Tamamlanmış, anonim, sentetik; bir arıza türünde tam 3 dolu kayıt (1000/1500/2000 TL; 1/2/3 gün), bir türde 2, bir türde 0; bazı kayıtlarda maliyet/süre boş; bazıları tamirsiz iade (analize girmemeli) |
| Rol bazlı hesap | 20 | 1–2 yönetici, 4–5 teknisyen, ≥ 13 müşteri (sahiplik testleri için servisleri olanlar) |

### 7.2 Test fikstürleri
`tests/` kendi küçük, **elle kurulmuş** fikstürlerini kullanır ve seed'e bağımlı değildir. Seed'e bağımlı olanlar yalnızca sistem, AI ve performans testleridir.

### 7.3 Hesaplar ve gizli bilgi
- Test hesaplarının parolaları seed çalıştırılırken **üretilir** ve depoya yazılmaz; yerelde ignore edilen bir dosyaya çıkarılır. UAT grubuna hesaplar ayrı kanaldan iletilir.
- `.env`, `*.db`, parola/anahtar dosyaları depoya girmez; yalnızca örnek yapılandırma (`.env.example`) tutulur.
- Teslimden önce gizli bilgi taraması yapılır.

### 7.4 AI etiketli sorgu seti
Dosya, test yürütmeden önce katalog anlık görüntüsü ve hash'iyle birlikte dondurulur. Her sorgu için beklenen karar (uyumlu, uyumsuz, belirsiz, ürün yok, yetersiz veri, reddedildi), beklenen ürün kodları ve kaynak gerekliliği etiketlenir. Katalog bağımlı alanlar, seed verisi kesinleştikten sonra tamamlanır.

### 7.5 Kullanılabilirlik ve UAT verisi
Kullanılabilirlik görev kartları ve gözlem formu `Test_Data/` altında tutulur; katılımcılar P1…P5 olarak kodlanır.

---

## 8. Takvim

Kesin teslim tarihleri: **Final teslim 12.12.2026**, **sunum 17.12.2026**. Fazlar ve planlanan günler:

| Faz | İçerik | Planlanan zaman |
|---|---|---|
| F0 | Hazırlık: depo, klasörler, şablonlar, korumalı `main`, etiketler | Perşembe 10.12.2026 |
| F1 | Test planlama ve test tasarımı (**kod öncesi**): bu plan, risk analizi, test senaryoları, izlenebilirlik matrisi iskeleti, test verisi | Perşembe 10.12.2026 |
| F2 | v1.0 geliştirme (dikey dilimler; her dilimde önce test iskeleti) | Perşembe akşam → Cuma 11.12.2026 |
| F3 | Statik doğrulama: Code Review ve statik analiz | Cuma 11.12.2026 |
| F4 | Dinamik testlerin yürütülmesi, hata kayıtları, `v1.0` etiketi | Cuma 11.12.2026 → Cumartesi sabahı |
| F5 | Bağımsız UAT | Cumartesi 12.12.2026 (ders sorumlusunun eşleştirmesine bağlı) |
| F6 | Değişiklik talebi, v1.1, retest ve regresyon | Cumartesi 12.12.2026 |
| F7 | Final değerlendirme: kalite metrikleri, V&V özeti, bireysel katkılar, AI kullanım beyanı, teslim | Cumartesi 12.12.2026 (gece) |
| Sunum | Demo ve bireysel sorular (teslim sonrası kod değişikliği yok) | 17.12.2026 |

Her faz bir "bitti" kapısıyla kapanır. Bir adım yetişmezse **Not Run / Blocked** olarak dürüstçe kaydedilir, kalan risk raporlanır.

**Zaman daralırsa kapsam kesme sırası (yalnızca bu sırayla ve gerekçesi raporlanarak):** (a) tarayıcı otomasyonu yerine `TestClient`; (b) arayüz cilası; (c) karşılaştırma ekranının en yalın tabloya indirilmesi; (d) ek performans optimizasyonu. **Asla kesilmeyecekler:** kod öncesi test planı ve tasarımı, 28 gereksinimlik izlenebilirlik matrisi, gerçek test sonuçları, BR-10/12/13/14/15 testleri, güvenlik/yetki testleri, çapraz PR incelemesi, CI.

---

## 9. Roller ve sorumluluklar

| Alan | Alper Serin | Rabia Kayıkcı |
|---|---|---|
| Altyapı | Depo, CI, `tools/`, ortam, yük testi | Seed veri toplama (cihaz/ürün + kaynak adresi) |
| Alan mantığı | Fiyat, durum makinesi, servis akışı, ödeme, stok, yetki, istatistik | Uyumluluk motoru, geçmiş istatistik, koruma (guard), kişisel veri maskeleme |
| Web/arayüz | Servis, müşteri, teklif, yönetim ekranları; tasarım sistemi stilleri | Katalog, donanım arama, karşılaştırma, geçmiş analiz ekranları |
| AI | İnceleyici | AI katmanı, LLM karar kapısı, AI değerlendirme seti |
| Test tasarımı | EP, BVA (fiyat), durum geçişi; sistem testleri; DT-1 | DT-2, DT-3; BVA (bütçe/RAM/GPU); AI sorgu seti |
| Testleri yazan | Mümkün olduğunca **diğer üyenin modülünü** test eder | Mümkün olduğunca **diğer üyenin modülünü** test eder |
| Kalite | Statik analiz baseline | Code Review raporu derleme |
| Rapor | Test planı, sistem/birim raporu, kapsam | Entegrasyon/AI raporu, UAT paketi, kalite metrikleri |
| Bireysel | Her üye kendi katkı belgesini ve AI kullanım beyanını yazar | |

Dağılım öneridir ve ihtiyaca göre yer değiştirebilir. Her üye **kendi GitHub hesabıyla** commit ve PR yapar; commit sayısı katkı ölçütü değildir. Her üye çapraz PR incelemesi yapar. Üretilen kodu ve testleri her üye anlayıp açıklayabilmelidir.

**Süreç kuralları:** dal adları `feat|fix|test|docs|ci/<alan>-<kısa>`; commit biçimi `tip(kapsam): açıklama [FR-xx][TC-x-nn]`; `main`'e doğrudan push yoktur; birleşme için diğer üyenin onayı ve yeşil CI gerekir; PR şablonu amaç, ilgili gereksinim/kullanıcı hikâyesi, test kanıtı ve kontrol listesini içerir.

---

## 10. Riskler

Risk kaydı ayrı bir dosyada tutulur: **`Risk_Analysis.xlsx`** (olasılık × etki = skor, 1–5 ölçeği). Skoru 12 ve üzeri olan riskler önce ve daha derin test edilir.

| ID | Risk | Skor |
|---|---|---|
| R-03 | Süre baskısı (teslim 12.12.2026) | 20 |
| R-01 | Uyumluluk motorunun yanlış karar vermesi | 15 |
| R-02 | LLM'in uydurma ürün/rakam/ID üretmesi | 15 |
| R-07 | Seed teknik verisinin üretici kaynaklarıyla doğrulanamaması | 12 |
| R-08 | Bağımsız UAT grubunun zamanlaması ve erişimi | 12 |

Kalan dokuz risk (R-04, R-05, R-06, R-09, R-10, R-11, R-12, R-13, R-14) ve tüm önlemler `Risk_Analysis.xlsx` içindedir. Riskler faz kapılarında yeniden puanlanır.

---

## 11. Giriş, çıkış, durdurma ve yeniden başlama kriterleri

**Giriş kriterleri (test yürütmeye başlamak için):**
- Test planı, test tasarımı ve izlenebilirlik matrisi iskeleti commit'lenmiştir.
- Uygulama derlenip çalıştırılabilmektedir.
- Başlangıç verisi yüklüdür.
- CI'da en az bir duman testiyle yeşil derleme vardır.
- Test hesapları hazırdır.

**Çıkış kriterleri (v1.0 ve v1.1 için):**
- 28 gereksinimin tamamı en az bir **tamamlanmış** testle değerlendirilmiştir.
- Açık *Critical* hata yoktur.
- Yürütülen testlerin ≥ %95'i başarılıdır.
- Coverage: statement ≥ %80 ve branch ≥ %70.
- NFR eşikleri karşılanmıştır (veya sapma gerekçelendirilmiştir).
- Karşılanmayan bir kriter varsa kalan riskler ve teslim kararı **gerekçelendirilir; başarısız sonuç gizlenmez**.

**Durdurma kriterleri:** uygulama başlamıyor; veri bozulması; giriş/yetkilendirme alanında bloklayıcı hata; CI altyapısı çökük; test verisi geçersiz.

**Yeniden başlama kriterleri:** kök neden düzeltilmiştir; duman testleri (sistem seviyesinde giriş ve oturum, entegrasyon seviyesinde servis oluşturma testleri) geçmiştir; etkilenen testler yeniden yürütülmüştür.

---

## 12. Hata yönetimi

- **Araç:** GitHub Issues. Bulunan her hata, gerçek bir Issue olarak açılır; hata kotası yoktur. Uydurma hata kaydı oluşturulmaz.
- **Etiketler:** `bug`, `severity:critical|high|medium|low`, `priority:P1…P4`, `req:FR-xx`, `tc:TC-x-nn`, `version:v1.0|v1.1`; ayrıca `enhancement` ve `change-request`.
- **Issue şablonu:** Bug ID (issue no), ilgili gereksinim/test, başlık, tespit edilen sürüm, ortam, yeniden üretim adımları, beklenen/gerçek sonuç, severity, priority, sorumlu, durum, kanıt, kök neden (biliniyorsa), düzeltme commit'i, düzeltilen sürüm, yeniden test sonucu.
- **Durum akışı:** New → Assigned → In Progress → Resolved → Retest → Closed; yeniden başarısız olursa **Reopened**.
- **Severity (etki) ≠ Priority (aciliyet):** *Critical* = veri kaybı / yetki aşımı / uygulama çöker; *High* = temel akış bozuk; *Medium* = geçici çözüm var; *Low* = kozmetik.
- **Raporlama:** `Bug_Report.xlsx` Issue bağlantılarıyla tek tek alanları içerir. Açık ve ertelenen hatalar gerekçeyle raporlanır.
- **Kalite metrikleri:** hata yoğunluğu = benzersiz **doğrulanmış** hata / KLOC; hata kapanış oranı = kapatılmış hata / raporlanan doğrulanmış hata × 100.

---

## 13. Teslim çıktıları

| Klasör | Çıktılar |
|---|---|
| `01_Requirements/` | İşverenin gereksinim belgeleri: proje vizyonu, SRS, kullanıcı hikâyeleri, kullanım senaryoları, gereksinim incelemesi |
| `02_Test_Planning/` | Bu test planı; `Risk_Analysis.xlsx`; `Test_Cases.xlsx` (tasarım sayfası + sürüm başına yürütme sayfası); `Traceability_Matrix.xlsx`; `Test_Data/` (seed dağılım şartları, AI sorgu seti, kullanılabilirlik görev kartları ve gözlem formu) |
| `03_Application/` | `src/`, `tests/`, gereksinim dosyaları, yapılandırma, `tools/` (kapsam, izlenebilirlik ve metrik betikleri) |
| `04_Static_Verification/` | `Code_Review_Report.pdf`, `Static_Analysis_Report.pdf` (+ ham JSON çıktıları) |
| `05_Dynamic_Testing/` | Birim, entegrasyon ve sistem (NFR dahil) test raporları; kapsam raporu |
| `06_Validation/` | `UAT_Report.pdf` |
| `07_Defect_Management/` | `Bug_Report.xlsx`, `Change_Request.pdf`, `Regression_Test_Report.pdf` |
| `08_Final_Assessment/` | `Quality_Metrics_Report.pdf`, `VV_Summary_Report.pdf`, `Individual_Contributions.pdf`, `AI_Usage_Declaration.pdf` |
| Kök | `README.md`, `.github/workflows/ci.yml`, `.gitignore` |

**Kalite metrikleri (v1.0 ve v1.1 yan yana, ham sayılar ve araçlarla):** Test Pass Rate = Pass / (Pass + Fail) × 100 (Blocked ve Not Run ayrı sayılır); Requirements Coverage = ≥ 1 tamamlanmış testle değerlendirilen gereksinim / 28 × 100; Defect Density; Defect Closure Rate; Statement ve Branch Coverage; AI kalite metrikleri; NFR sonuçları. Payda 0 ise **N/A** yazılır.

**V&V özeti:** *Doğrulama* = gereksinim incelemesi (işveren), kod incelemesi, statik analiz, teknik gereksinimlere uygunluk testleri. *Geçerleme* = bağımsız UAT, kullanılabilirlik testi, AI kalite protokolü. Hangi iddianın hangi kanıtla desteklendiği tabloyla gösterilir; çıkarılan dersler, açık hatalar, kalan riskler ve kabul kararı yazılır.

---

## Ek A — Planlanan test kataloğu (özet)

Ayrıntılı test senaryoları (ID, gereksinim, teknik, tür, ön koşul, veri, adımlar, beklenen sonuç) `Test_Cases.xlsx` içinde yer alır. Planlanan hacim:

| Önek | Seviye | Planlanan adet |
|---|---|---|
| TC-U | Birim | 29 |
| TC-I | Entegrasyon | 11 |
| TC-S | Sistem (işlevsel) | 13 |
| TC-N | Sistem (işlevsel olmayan: NFR-01…08) | 8 |
| TC-A | UAT senaryosu | 8 |
| TC-R | Regresyon | ≥ 6 (v1.1'de seçilir) |

Planlanan sayılar sonuç değildir. Test yürütülene kadar tüm testlerin durumu **Not Run**'dır.
