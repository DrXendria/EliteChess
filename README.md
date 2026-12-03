# ♟️ Elite Chess Tournament Manager

**Elite Chess**, aktif **2026 FIDE turnuva kurallarına** (C.04.1–C.04.5, C.05, C.07, B.02, TRF16) tam uyumlu, modern arayüzlü, canlı yayın & QR kod destekli, çapraz platform (Windows & Linux) açık kaynaklı bir satranç turnuva yönetim yazılımıdır.

![Elite Chess Logo](resources/logo.png)

## 🚀 Öne Çıkan Özellikler

* **FIDE Dutch-Swiss (C.04.3 — 1 Şubat 2026) & Baku Acceleration (C.04.5):**
  * MRV geri izleme ve bracket collapse ile sıfır rövanş garantisi (C1), PAB uygunluk kontrolü (C2/C9), son tur topscorer renk istisnası (C3), floater geçmişi (C14–C17), planlı yarım/sıfır puan bye desteği ve resmi FIDE C.04.2.D masa sıralaması.
  * Opsiyonel harici FIDE onaylı **JaVaFo** (`javafo.jar`) motoru entegrasyonu.
* **Round-Robin (FIDE C.05 Berger) & Takım İsviçre (FIDE C.04.4):**
  * Tek/çift devreli resmi Berger tabloları; Takım İsviçre'de Maç Puanı (2-1-0), Masa Puanı, Takım Buchholz, rövanşsız eşlendirme, B-S-B-S masa renk değişimi ve özel Takım Sıralaması tablosu.
* **FIDE C.07 Eşitlik Bozma (1 Mart 2026) & FIDE B.02 Reyting (2025/2026):**
  * Buchholz ailesi (Cut-1/2, Median-1/2 VUR öncelikli, AOB, gerçek Fore-Buchholz), Sonneborn-Berger, Koya, dinamik Kişisel Karşılaşma (Art. 6), TPR, ARO (yarıdan yukarı yuvarlama) ve Art. 16 oynanmamış tur yönetimi.
  * Resmi FIDE `P_D` tablosu, dinamik K-faktörü (`40 / 20 / 10`) ve 1 Ekim 2025 tarihli `2650+` 400-puan istisnası.
* **📡 Canlı Yayın & QR Kod Salon Paylaşımı:**
  * Gömülü thread-safe HTTP/JSON sunucusu, TR/EN dil değiştiricili ve XSS korumalı mobil uyumlu web arayüzü, Cloudflare Tunnel / `localhost.run` entegrasyonu, canlı QR kod önizleme ve yazdırılabilir **QR Afişi PDF**.
* **🖨️ Yazdırılabilir A4 PDF, FIDE TRF16, Excel & HTML Raporlar:**
  * Tek tıkla A4 PDF (Sıralama, Eşlendirme Listesi, Başlangıç Listesi, Masa Sonuç Fişleri, Kategori & Ödül Raporu), FIDE **TRF16** (`XXR`, `XXC`, `001`, `013`), `.xlsx` ve `.html`.
* **⚖️ Hakem Araçları & Kategori Ödülleri:**
  * FIDE C1 rövanş kontrollü **Manuel Eşlendirme Düzenleyici**, Genel / Kadınlar / U10–U18 / Rating altı **Kategori Sıralamaları** ve tek ödül kuralı, FIDE XML / `.nat` / `.csv` / `.xlsx` içe aktarma.
* **🎨 Modern Arayüz & Çoklu Dil (TR / EN):**
  * PyQt6 ile Açık, Koyu, Modern Koyu ve Sistem (Windows & Linux otomatik algılama) temaları + anlık Türkçe/İngilizce geçişi.

## 🛠️ Kurulum

```bash
git clone https://github.com/DrXendria/EliteChess.git
cd EliteChess
pip install -r requirements.txt
python main.py
```

## 🧪 Testler

```bash
QT_QPA_PLATFORM=offscreen python test_suite_all.py
python test_tiebreak.py
```

## 📦 Derleme & Dağıtım

* **Windows (`.exe`):** `build.bat`
* **Linux (Binary + `.rpm`):** `./build_linux.sh`
* **Arch Linux:** `packaging/arch/PKGBUILD`
* **CI/CD:** GitHub Actions her push/PR'da tüm testleri koşar; `v*` tag'lerinde Windows `.exe` ve Linux `.rpm` paketlerini otomatik olarak GitHub Releases'a yayınlar.

## ⚖️ Lisans

Bu proje **GNU GPLv3** lisansı ile lisanslanmıştır. Detaylar için [LICENSE](LICENSE) dosyasına göz atabilirsiniz.

## ✍️ Geliştirici

**Emir Cica** — *Elite Chess Tournament Manager*
