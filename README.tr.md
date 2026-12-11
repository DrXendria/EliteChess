<div align="center">
  <img src="resources/logo.png" alt="Elite Chess Logo" width="128" style="border-radius: 24px;" />
  <h1>Elite Chess Tournament Manager</h1>
  <p>
    <strong>Aktif 2026 FIDE kurallarına tam uyumlu, modern arayüzlü, açık kaynaklı satranç turnuva yönetim ve canlı yayın platformu.</strong>
  </p>

  <p>
    <a href="README.md">🇬🇧 English</a> &nbsp;|&nbsp; <strong>🇹🇷 Türkçe</strong>
  </p>

  <p>
    <a href="https://github.com/DrXendria/EliteChess/releases/latest">
      <img src="https://img.shields.io/github/v/release/DrXendria/EliteChess?style=flat-square&color=18191c&labelColor=2b2f38" alt="Son Sürüm" />
    </a>
    <img src="https://img.shields.io/badge/FIDE-2026%20Uyumlu-22c55e?style=flat-square&labelColor=2b2f38" alt="FIDE 2026 Uyumlu" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&labelColor=2b2f38" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/UI-PyQt6-41cd52?style=flat-square&labelColor=2b2f38" alt="PyQt6" />
    <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-64748b?style=flat-square&labelColor=2b2f38" alt="Platformlar" />
    <a href="LICENSE">
      <img src="https://img.shields.io/badge/Lisans-GPLv3-blue?style=flat-square&labelColor=2b2f38" alt="GPLv3 Lisans" />
    </a>
  </p>
</div>

---

## Genel Bakış

**Elite Chess Tournament Manager**, hakemler, kulüpler, okullar ve federasyonlar için geliştirilmiş; **aktif 2026 FIDE kurallarını**, **Swiss-Manager düzeyinde hakem araçlarını** ve **dahili Chess-Results tarzı canlı web yayınını** tek bir kurulumda birleştiren modern, açık kaynaklı ve çapraz platform bir satranç turnuva yönetim yazılımıdır.

Gerçek masa başı turnuvalarda sahada test edilen Elite Chess; **Minimal Granit Monokrom** masaüstü tasarımı (Açık, Koyu, Modern Koyu ve Sistem temaları), dar pencerelerde otomatik küçülen sol menü düzeni (tek tıkla klasik üst sekmelere dönüş), klavyeden saniyeler içinde hızlı sonuç girişi, A4 PDF raporları ve tüm işletim sistemlerinde otomatik kurulan Cloudflare Tunnel canlı yayın desteği sunar.

---

## Öne Çıkan Özellikler

### 2026 FIDE Eşlendirme Motorları
- **İsviçre Sistemi (FIDE C.04.3 Dutch — 1 Şubat 2026):**
  - Üst torba / alt torba (`S1` / `S2`) eşleştirmesi, MRV geri izleme ve bracket collapse ile **sıfır rövanş garantisi (`C1`)**.
  - Tam **PAB uygunluk kontrolü (`C2` / `C9`)**, son tur topscorer istisnalı mutlak renk kuralı (`C3`), renk geçmişi dengeleme (`Madde 5.2`), floater tekrarından kaçınma (`C14–C17`), önceden planlı yarım/sıfır puan bye ve resmi **FIDE C.04.2.D** masa sıralaması.
  - Büyük turnuvalar için **Baku Hızlandırma (`C.04.5`)** desteği.
  - Opsiyonel harici FIDE onaylı **JaVaFo (`javafo.jar`)** entegrasyonu (bulunamazsa yerleşik motora sorunsuz geçiş).
- **Round-Robin (FIDE C.05 Berger Tabloları):** Tek ve Çift devreli resmi Berger tabloları, sabit pivot BYE yerleşimi ve dengeli renk dağılımı.
- **Takım İsviçre (FIDE C.04.4):** Maç Puanı (`2–1–0`), Masa Puanı, Takım Buchholz (Madde 16.4.2 BYE tavanlı), rövanşsız takım eşlendirmesi, `B–S–B–S` masa renk düzeni ve ayrı Takım Sıralaması.

### 2026 FIDE Eşitlik Bozma & Canlı Rating Motoru
- **23 Eşitlik Bozma Sistemi (FIDE C.07 — 1 Mart 2026):**
  - **Buchholz ailesi:** `BH`, `BH-C1`, `BH-C2`, `BH-M1`, `BH-M2` (**Madde 16.5.1 VUR öncelikli** kesim), `AOB` ve gerçek **Fore-Buchholz (`FB`, Madde 8.3)**.
  - **Rakip + Puan:** `SB`, `SB-C1`, `KS` (Koya).
  - **Dinamik Kişisel Karşılaşma / İkili Averaj (`DE`, Madde 6):** Yalnızca eşit puandaki alt grup içinde değerlendirilir, hükmen sonuçları hariç tutar.
  - **Performans & Kayıt:** `WIN`, `WON`, `BPG`, `BWG`, `PS`, `REP`, `STD`, `TPN`, `ARO`, `ARO-C1`, `TPR`, `RTNG` — tamamında resmi **FIDE Madde 10.1 yarıdan yukarı (half-up) yuvarlama**.
  - **Oynanmamış Turlar (`Madde 16.2–16.4`):** 5 kategorili sınıflandırma (`16.2.1–16.2.5`), rakip düzeltilmiş puanı (`16.3`) ve sanal rakip tavanı (`0.5 × tamamlanan_tur`, turnuva sonunda tam `0.5 × toplam_tur`).
- **FIDE B.02 Canlı Rating & TPR (2025/2026 Kuralları):**
  - Resmi FIDE `P_D` tablosu (`Tablo 8.1b`), dinamik K-faktörü (`40 / 20 / 10`) ve **1 Ekim 2025 tarihli `2650+` 400-puan istisnası**.
  - Masaüstü oyuncu detay penceresi, sıralama tablosu ve canlı web yayınının tamamı birebir aynı ortak `TPR` / `ΔR` motorunu kullanır.

### Dahili Canlı Web Yayını & Stüdyo Önizleme
- **Chess-Results Seviyesinde Mobil Web Arayüzü:** Gömülü thread-safe HTTP/1.1 + JSON sunucusu (`RLock`, XSS koruması, path-traversal engeli), masaüstüyle birebir aynı **Minimal Granit Monokrom glassmorphism** (Açık & Koyu) tasarımı ve anlık `TR / EN` dil geçişi.
- **4 Canlı Görünüm:**
  - **Sıralama:** Sıra, Başlangıç `No.`, Ünvan, Rating & canlı `ΔR`, Puan, ilk 3 eşitlik bozma ve `Rp` (TPR).
  - **Eşlendirmeler:** Tur seçici, masa rozetleri, başlangıç `#No.`, tur öncesi puanlar ve anlık sonuçlar.
  - **Çapraz Tablo (`R1..Rn`):** Klasik Chess-Results matrisi (`12w1`, `4b½`, `+1 BYE`).
  - **Takımlar & Oyuncu Profili:** Herhangi bir sporcuya tıklandığında canlı rating, `ΔR`, `K`-faktörü, `TPR`, güncel masa kartı, tüm eşitlik bozmalar ve tıklanabilir maç geçmişi.
- **Tek Tıkla Cloudflare Tunnel (Windows, Linux & macOS):**
  - `cloudflared` kurulu olmayan bilgisayarlarda **3 katmanlı yedekli indirici** (`urllib + certifi` → sistem `curl` → Windows PowerShell, macOS `.tgz` açma & quarantine kaldırma) ile resmi aracı otomatik kurar, `--version` doğrulaması yapar ve `--protocol http2` ile başlatır.
  - Kenar sunucu bağlantısı (`Registered tunnel connection`) ve DNS yayılımı doğrulandıktan sonra linki ve **QR Kod**'u (tek tıkla **A4 QR Afişi PDF** çıktısıyla) hazır eder.
- **Uygulama İçi Canlı Site Önizleme:** Canlı Yayın sekmesinin sağ sütununda izleyicilerin gördüğü sıralama ve eşlendirmelerin anlık önizlemesi.

### Hakem Üretkenlik Araçları & Raporlama
- **Klavyeyle Hızlı Sonuç Girişi:** Fareye dokunmadan tüm turu saniyeler içinde girme; alt masadan üstteki boş masalara otomatik sarma ve fare/dropdown senkronizasyonu.
- **Otomatik FIDE/TSF Hükmen Mağlubiyet Kontrolü:** *Turu Tamamla* dendiğinde o turda hükmen yenilen aktif sporcular listelenir; gelmeyenleri tek tıkla sonraki turlardan çıkarabilir, devam edecek geç kalanların tikini kaldırabilirsin.
- **Manuel Eşlendirme Düzenleyici:** FIDE `C1` rövanş kontrollü renk takası ve masa değişikliği.
- **İçe & Dışa Aktarma:**
  - **İçe Aktarma:** Excel (`.xlsx`), CSV, `.nat` ve FIDE XML sporcu listeleri (akıllı sütun algılama ile).
  - **Dışa Aktarma:** Yazdırılabilir A4 **PDF** (Sıralama, Tur Öncesi Puanlı Eşlendirme, Başlangıç Listesi, Kesilebilir Masa Sonuç Fişleri, Kategori Ödülleri, QR Afişi), resmi **FIDE TRF16** (`XXR`, `XXC`, `001`, `013`), **Excel (`.xlsx`)** ve **HTML**.
- **Kategori & Ödül Motoru:** Genel, Kadınlar, U10–U18, 1800 / 1600 Rating Altı sıralamaları ve opsiyonel *tek ödül* kuralı.

---

## Hızlı Sonuç Girişi Kısayolları

**Turlar** sekmesindeyken fare kullanmadan tüm masaların sonuçlarını hızla girebilirsin:

| Tuş | İşlev |
| :---: | :--- |
| `1` | Beyaz kazanır (`1 - 0`) ve sonraki masaya geç |
| `2` | Berabere (`½ - ½`) ve sonraki masaya geç |
| `3` | Siyah kazanır (`0 - 1`) ve sonraki masaya geç |
| `4` | Beyaz hükmen kazanır (`1 - 0 (f)`) ve geç |
| `5` | Siyah hükmen kazanır (`0 - 1 (f)`) ve geç |
| `6` | Çift hükmen mağlubiyet (`0 - 0 (f)`) ve geç |
| `7` / `8` | Yarım puan (`½ bye`) / Sıfır puan (`0 bye`) |
| `0` / `Del` | Seçili masanın sonucunu temizle |
| `Backspace` | Bir önceki masaya dön |
| `↑` / `↓` | Oynanabilir masalar arasında gezin |
| `Tab` | Sonraki sonucu girilmemiş (boş) masaya atla |
| `Home` | 1. masaya dön |

---

## FIDE Kuralları Uyumluluk Tablosu

| FIDE Yönetmeliği | Kapsam | Durum |
| :--- | :--- | :---: |
| **C.04.1 & C.04.2** | Genel İsviçre kuralları, başlangıç sıralaması, masa sıralaması | ✅ |
| **C.04.3 (Şubat 2026)** | Dutch İsviçre eşlendirme (`C1–C17`, PAB, topscorer `C3`, renk tahsisi `Madde 5.2`) | ✅ |
| **C.04.4** | Takım İsviçre (Maç Puanı `2–1–0`, Masa Puanı, Takım Buchholz, `B–S` masalar) | ✅ |
| **C.04.5** | Büyük İsviçre turnuvaları için Baku Hızlandırma | ✅ |
| **C.05** | Resmi Berger Tabloları (Tek & Çift Devreli Round-Robin) | ✅ |
| **C.07 (Mart 2026)** | 23 Eşitlik Bozma, Dinamik `DE` (`Madde 6`), `FB` (`Madde 8.3`), Oynanmamış Turlar (`Madde 16`) | ✅ |
| **B.02 (Ekim 2025)** | Rating `P_D` tablosu, dinamik K-faktörü (`40/20/10`), `2650+` 400-puan kuralı | ✅ |
| **TRF16** | Resmi FIDE Turnuva Rapor Dosyası dışa aktarımı (`001`, `013`, `XXR`, `XXC`) | ✅ |

---

## Kurulum & Hızlı Başlangıç

### Hazır Kurulum Paketleri (Önerilen)
**Windows (`.exe`)** ve **Linux (`.rpm`)** için en güncel hazır paketleri [GitHub Releases](https://github.com/DrXendria/EliteChess/releases/latest) sayfasından indirebilirsin.

### Kaynak Koddan Çalıştırma (Windows / Linux / macOS)
```bash
git clone https://github.com/DrXendria/EliteChess.git
cd EliteChess
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### Arch Linux (PKGBUILD)
```bash
cd packaging/arch
makepkg -si
```

---

## Proje Mimarisi

```text
EliteChess/
├── main.py                # Uygulama giriş noktası ve Qt başlatıcı
├── main_window.py         # Ana arayüz (Sidebar/Üst Sekmeler, Dashboard, Tablolar, Yayın Stüdyosu)
├── ui_theme.py            # Minimal Granit Monokrom temalar (Açık, Koyu, Modern Koyu, Sistem)
├── dialogs.py             # Turnuva, Oyuncu, İçe Aktarma, Manuel Eşlendirme, Detay ve Açılış pencereleri
├── models.py              # Veri modelleri, FIDE B.02 reyting motoru, Madde 16 sınıflandırması
├── pairing.py             # FIDE C.04.3 Dutch Swiss, C.04.5 Baku, C.05 Berger, C.04.4 Takım İsviçre
├── javafo_engine.py       # Opsiyonel harici FIDE JaVaFo (javafo.jar) entegrasyonu
├── tiebreak.py            # FIDE C.07 eşitlik bozma motoru, TPR, Takım Sıralaması
├── tournament_io.py       # JSON/SWT, Excel, HTML, TRF16, A4 PDF raporları, Kategori Ödül motoru
├── web_server.py          # Thread-safe HTTP/1.1 + JSON canlı yayın sunucusu ve glassmorphism arayüzü
├── database.py            # SQLite otomatik kayıt veritabanı (~/SCTM_Data/tournaments.db)
├── qr_utils.py            # Saf Python QR kod üreteci (PNG/QPixmap/Data URI)
├── i18n.py                # Anlık Türkçe / İngilizce dil desteği
├── test_suite_all.py      # Kapsamlı FIDE, güvenlik, arayüz ve regresyon test paketi
├── test_tiebreak.py       # Eşitlik bozma ve oynanmamış tur doğrulama testleri
└── packaging/             # RPM spec, Arch PKGBUILD ve PyInstaller derleme betikleri
```

---

## Testler & Derleme

### Otomatik Testleri Çalıştırma
```bash
QT_QPA_PLATFORM=offscreen python test_suite_all.py
python test_tiebreak.py
```

### Kurulum Paketi Derleme
- **Windows (`.exe`):** `build.bat`
- **Linux (İkili Paket + `.rpm`):** `./build_linux.sh`
- **CI/CD:** GitHub Actions (`.github/workflows/release.yml`) her push/PR'da tüm başsız FIDE & güvenlik testlerini koşar; `v*` etiketlerinde Windows `.exe` ve Linux `.rpm` paketlerini otomatik olarak GitHub Releases'a yükler.

---

## Lisans

Bu proje **GNU General Public License v3.0** ile lisanslanmıştır — ayrıntılar için [LICENSE](LICENSE) dosyasına bakabilirsiniz.

## Geliştirici

**Emir Cica ([@DrXendria](https://github.com/DrXendria))** — *Elite Chess Tournament Manager*
