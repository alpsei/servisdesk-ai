## Amaç
<!-- Bu PR ne yapıyor ve neden? -->

## İlgili gereksinim / kullanıcı hikâyesi
<!-- Örn: FR-06, US-06, BR-03 -->

## İlgili test ID'leri
<!-- Örn: TC-U-01, TC-I-03 -->

## Test kanıtı
<!-- Gerçek çıktıyı yapıştırın (pytest özeti, coverage). Çalıştırılmayan test "Not Run" yazılır. -->

## Ekran görüntüsü / çıktı
<!-- Arayüz veya çıktı değişikliği varsa ekleyin. -->

## Kontrol listesi (Code Review)
- [ ] Algoritmik doğruluk: kurallar SRS'e uygun
- [ ] Okunabilirlik ve modülerlik; gereksiz tekrar yok
- [ ] Hata yönetimi: başarısız işlem kısmi kayıt bırakmıyor (atomiklik)
- [ ] Güvenlik: yetki (nesne düzeyinde sahiplik), girdi doğrulama, gizli bilgi yok
- [ ] Test yeterliliği: pozitif ve negatif senaryo; `tc` / `req` işaretleri (marker) var
- [ ] Para tamsayı kuruş; float kullanılmadı
- [ ] CI yeşil
- [ ] Diğer ekip üyesi inceledi ve onayladı
