# Yapay Zekâ Destekli Teknik Servis ve Müşteri Takip Sistemi

Yazılım Doğrulama ve Geçerleme (V&V) dersi final projesi — 2026–2027 Güz, Doç. Dr. Serap ERGÜN.

> Taslak. Bu proje yalnız çalışan bir uygulama değil, yazılım kalitesine ilişkin kanıt üretmeyi amaçlar.

## Ekip

| Rol | Üyeler |
|---|---|
| Geliştirici + QA | Alper Serin, Rabia Kayıkcı |
| İşveren (gereksinimler) | Zeynep Bahar Evcil, Dilara Bebek |

## Klasör yapısı

| Klasör | İçerik |
|---|---|
| `01_Requirements/` | [Proje vizyonu](01_Requirements/Project_Vision.pdf), [SRS](01_Requirements/SRS.pdf), [kullanıcı hikâyeleri](01_Requirements/User_Stories.pdf), [kullanım senaryoları](01_Requirements/Use_Case_Specs.pdf), [gereksinim incelemesi](01_Requirements/Requirements_Review.pdf) |
| `02_Test_Planning/` | [Test planı (PDF)](02_Test_Planning/Software_Test_Plan.pdf) ([md](02_Test_Planning/Software_Test_Plan.md)), [risk analizi](02_Test_Planning/Risk_Analysis.xlsx), [test senaryoları](02_Test_Planning/Test_Cases.xlsx), [izlenebilirlik matrisi](02_Test_Planning/Traceability_Matrix.xlsx), [test verisi](02_Test_Planning/Test_Data/) |
| `03_Application/` | Uygulama: `src/`, `tests/`, `tools/` |
| `04_Static_Verification/` | [Statik analiz raporu](04_Static_Verification/Static_Analysis_Report.pdf) ([md](04_Static_Verification/Statik_Analiz_Raporu.md)), [ham araç çıktıları](04_Static_Verification/raw/) |
| `05_Dynamic_Testing/` | [Birim test raporu](05_Dynamic_Testing/Unit_Test_Report.pdf), [entegrasyon test raporu](05_Dynamic_Testing/Integration_Test_Report.pdf), [sistem test raporu](05_Dynamic_Testing/System_Test_Report.pdf), [manuel test yürütme raporu](05_Dynamic_Testing/Test_Yurutme_Raporu.pdf) ([md](05_Dynamic_Testing/Test_Yurutme_Raporu.md); kanıtlar `kanit/`), [kod kapsamı raporu](05_Dynamic_Testing/Coverage_Report/index.html) ([coverage.txt](05_Dynamic_Testing/Coverage_Report/coverage.txt)), [ham test çıktıları](05_Dynamic_Testing/raw/) |
| `06_Validation/` | [UAT raporu](06_Validation/UAT_Report.pdf) ([md](06_Validation/UAT_Raporu.md)), [UAT yeniden test ve ek testler](06_Validation/UAT_Yeniden_Test_12.12.2026.md), kanıtlar `kanit/` |
| `07_Defect_Management/` | [Hata kayıtları (Bug_Report)](07_Defect_Management/Bug_Report.xlsx), [hata raporu](07_Defect_Management/Hata_Raporu.pdf) ([md](07_Defect_Management/Hata_Raporu.md)), [değişiklik talebi CR-01](07_Defect_Management/Change_Request_CR-01.md) |
| `08_Final_Assessment/` | [Kalite metrikleri](08_Final_Assessment/Quality_Metrics_Report.pdf), [V&V özeti](08_Final_Assessment/VV_Summary_Report.pdf), [bireysel katkılar](08_Final_Assessment/Individual_Contributions.pdf), [YZ kullanım beyanı](08_Final_Assessment/AI_Usage_Declaration.pdf), [QA final değerlendirmesi](08_Final_Assessment/QA_Final_Degerlendirme.md) |
| `.github/` | CI iş akışları, PR ve Issue şablonları |

## Kurulum ve test komutları

Kurulum, çalıştırma ve test komutları F2 aşamasında eklenecektir.
