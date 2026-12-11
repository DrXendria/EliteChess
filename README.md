<div align="center">
  <img src="resources/logo.png" alt="Elite Chess Logo" width="128" style="border-radius: 24px;" />
  <h1>Elite Chess Tournament Manager</h1>
  <p>
    <strong>A modern, open-source, 2026 FIDE-compliant chess tournament management suite &amp; live web broadcast platform.</strong>
  </p>

  <p>
    <strong>🇬🇧 English</strong> &nbsp;|&nbsp; <a href="README.tr.md">🇹🇷 Türkçe</a>
  </p>

  <p>
    <a href="https://github.com/DrXendria/EliteChess/releases/latest">
      <img src="https://img.shields.io/github/v/release/DrXendria/EliteChess?style=flat-square&color=18191c&labelColor=2b2f38" alt="Latest Release" />
    </a>
    <img src="https://img.shields.io/badge/FIDE-2026%20Compliant-22c55e?style=flat-square&labelColor=2b2f38" alt="FIDE 2026 Compliant" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&labelColor=2b2f38" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/UI-PyQt6-41cd52?style=flat-square&labelColor=2b2f38" alt="PyQt6" />
    <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-64748b?style=flat-square&labelColor=2b2f38" alt="Platforms" />
    <a href="LICENSE">
      <img src="https://img.shields.io/badge/License-GPLv3-blue?style=flat-square&labelColor=2b2f38" alt="GPLv3 License" />
    </a>
  </p>
</div>

---

## Overview

**Elite Chess Tournament Manager** is a cross-platform desktop application built for arbiters, clubs, schools, and federations who want a clean, fast, modern alternative to legacy pairing software — combining **full 2026 FIDE compliance**, **Swiss-Manager-grade arbiter workflows**, and a **built-in Chess-Results-style live web broadcast** in a single zero-dependency executable.

Battle-tested in live over-the-board tournaments, Elite Chess ships with a **Minimal Granite Monochrome** desktop interface (Light, Dark, Modern Dark, and System themes), a responsive collapsible sidebar (with a 1-click toggle to classic top tabs), keyboard-driven rapid result entry, printable A4 PDF reports, and 1-click internet publishing via Cloudflare Tunnel with automatic cross-platform setup.

---

## Key Features

### FIDE 2026 Pairing Engines
- **Dutch-Swiss System (FIDE C.04.3 — effective 1 Feb 2026):**
  - Top-half vs. bottom-half (`S1` / `S2`) transposition search with MRV backtracking and progressive bracket collapse guaranteeing **zero rematches (`C1`)**.
  - Full **PAB eligibility (`C2` / `C9`)**, absolute color-preference enforcement with the **final-round topscorer exception (`C3`)**, color allocation history (`Art. 5.2`), float-repetition avoidance (`C14–C17`), pre-scheduled half/zero-point byes, and official **FIDE C.04.2.D** board ordering.
  - **Baku Acceleration (`C.04.5`)** for large Swiss events.
  - Optional external FIDE-endorsed **JaVaFo** (`javafo.jar`) engine integration with seamless built-in fallback.
- **Round-Robin (FIDE C.05 Berger Tables):** Single and Double Round-Robin with strict pivot BYE placement and balanced color alternation.
- **Team Swiss (FIDE C.04.4):** Match Points (`2–1–0`), Game Points, Team Buchholz (with Art. 16.4.2 BYE cap), rematch-free team backtracking, alternating `W–B–W–B` board colors, and dedicated Team Standings.

### FIDE 2026 Tie-Breaks & Live Rating Engine
- **23 Tie-Break Systems (FIDE C.07 — effective 1 Mar 2026):**
  - **Buchholz family:** `BH`, `BH-C1`, `BH-C2`, `BH-M1`, `BH-M2` (with **Art. 16.5.1 VUR-first** cutting), `AOB`, and true **Fore-Buchholz (`FB`, Art. 8.3)**.
  - **Opponent + Score:** `SB`, `SB-C1`, `KS` (Koya).
  - **Dynamic Direct Encounter (`DE`, Art. 6):** Evaluated strictly within tied subgroups, excluding forfeits and averaging multi-game pairs.
  - **Record & Rating:** `WIN`, `WON`, `BPG`, `BWG`, `PS`, `REP`, `STD`, `TPN`, `ARO`, `ARO-C1`, `TPR`, `RTNG` — all using official **FIDE Art. 10.1 half-up rounding**.
  - **Unplayed Rounds Management (`Art. 16.2–16.4`):** Automatic 5-category classification (`16.2.1–16.2.5`), opponent adjusted scores (`16.3`), and dummy opponent capping (`0.5 × completed_rounds`, converging to `0.5 × num_rounds` at tournament completion).
- **FIDE B.02 Live Rating & TPR (2025/2026 Active Rules):**
  - Official FIDE `P_D` conversion table (`Table 8.1b`), dynamic K-factor (`40 / 20 / 10`), and the **1 Oct 2025 `2650+` 400-point rule amendment**.
  - Unified single-source-of-truth performance rating (`Rp` / `TPR`) shared identically across desktop player profiles, standings, and the live web broadcast.

### Built-in Live Web Broadcast & Studio Preview
- **Chess-Results-Grade Mobile Web App:** Thread-safe embedded HTTP/1.1 + JSON server (`RLock`-protected, XSS-escaped, path-traversal hardened) synced to the same **Minimal Granite Monochrome glassmorphism** theme (Light & Dark) with live `TR / EN` switching.
- **4 Live Views:**
  - **Standings:** Rank, Starting `No.`, Title, Rating & live `ΔR`, Score, top 3 tie-breaks, and `Rp` (TPR).
  - **Pairings:** Round selector, board pills, starting `#No.`, pre-round entering scores, and live results.
  - **Crosstable (`R1..Rn`):** Classic Chess-Results matrix (`12w1`, `4b½`, `+1 BYE`).
  - **Teams & Interactive Player Modal:** Click any player anywhere to see live rating, `ΔR`, `K`-factor, `TPR`, current board banner, full tie-break strip, and clickable match history.
- **1-Click Cloudflare Tunnel (Windows, Linux & macOS):**
  - Automatically downloads, verifies (`--version`), and launches official `cloudflared` (`--protocol http2`) on fresh machines using a **3-layer resilient downloader** (`urllib + certifi` → OS-native `curl` → Windows PowerShell fallback, plus macOS `.tgz` extraction & quarantine removal).
  - Waits for edge registration (`Registered tunnel connection`) and DNS readiness before surfacing the link and **QR Code** (with 1-click **A4 QR Poster PDF** export).
- **In-App Live Site Preview:** Dual-column Broadcast Studio with a real-time preview of Standings & Pairings right inside the desktop app.

### Arbiter Productivity & Reporting
- **Focus-Independent Rapid Keyboard Result Entry:** Enter results across boards in seconds with auto-advance, bottom-to-top wrap-around to remaining undecided boards, and full mouse/dropdown sync.
- **Automatic FIDE/TSF Forfeit-Loser Withdrawal Prompt:** Upon completing a round, any active player who lost by forfeit is automatically presented in a checklist dialog so arbiters can withdraw no-shows in 1 click without accidentally dropping late arrivals who plan to continue.
- **Manual Pairing Editor:** Color swaps and board edits with live **FIDE C1 rematch validation**.
- **Import & Export:**
  - **Import:** Excel (`.xlsx`), CSV, Turkish National Rating (`.nat`), and FIDE XML player lists with smart column auto-detection.
  - **Export:** Printable A4 **PDF** reports (Standings, Pairings with pre-round scores, Starting Rank, Cut-ready Board Result Slips, Category Awards, QR Poster), official **FIDE TRF16** (`XXR`, `XXC`, `001`, `013`), **Excel (`.xlsx`)**, and standalone **HTML**.
- **Category & Prize Engine:** Overall, Women, U10–U18, Under-1800 / Under-1600 rankings with optional *no-duplicate-prize* allocation.

---

## Rapid Keyboard Result Entry

On the **Rounds** tab, simply type keys to fly through an entire round without touching the mouse:

| Key | Action |
| :---: | :--- |
| `1` | White wins (`1 - 0`) & advance |
| `2` | Draw (`½ - ½`) & advance |
| `3` | Black wins (`0 - 1`) & advance |
| `4` | White wins by forfeit (`1 - 0 (f)`) & advance |
| `5` | Black wins by forfeit (`0 - 1 (f)`) & advance |
| `6` | Double forfeit (`0 - 0 (f)`) & advance |
| `7` / `8` | Half-point (`½ bye`) / Zero-point (`0 bye`) |
| `0` / `Del` | Clear result on current board |
| `Backspace` | Step back to previous board |
| `↑` / `↓` | Move selection across playable boards |
| `Tab` | Jump directly to next undecided board (wraps to top) |
| `Home` | Jump to Board 1 |

---

## FIDE Handbook Compliance Matrix

| FIDE Regulation | Scope | Status |
| :--- | :--- | :---: |
| **C.04.1 & C.04.2** | General Swiss rules, seeding (`Rating → Title → Alphabetical`), board ordering | ✅ |
| **C.04.3 (Feb 2026)** | Dutch Swiss pairing (`C1–C17`, PAB, topscorer `C3`, color allocation `Art. 5.2`) | ✅ |
| **C.04.4** | Team Swiss (Match Points `2–1–0`, Game Points, Team Buchholz, `W–B` boards) | ✅ |
| **C.04.5** | Baku Acceleration for large Swiss tournaments | ✅ |
| **C.05** | Official Berger Tables (Single & Double Round-Robin) | ✅ |
| **C.07 (Mar 2026)** | 23 Tie-Breaks, Dynamic `DE` (`Art. 6`), `FB` (`Art. 8.3`), Unplayed Rounds (`Art. 16`) | ✅ |
| **B.02 (Oct 2025)** | Rating `P_D` table, dynamic K-factor (`40/20/10`), `2650+` 400-pt amendment | ✅ |
| **TRF16** | Official FIDE Tournament Report File export (`001`, `013`, `XXR`, `XXC`) | ✅ |

---

## Installation & Quick Start

### Prebuilt Releases (Recommended)
Download the latest prebuilt binary for **Windows (`.exe`)** or **Linux (`.rpm`)** from the [GitHub Releases](https://github.com/DrXendria/EliteChess/releases/latest) page.

### Run from Source (Windows / Linux / macOS)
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

## Project Architecture

```text
EliteChess/
├── main.py                # Application entrypoint & Qt bootstrap
├── main_window.py         # Main UI shell (Sidebar/TopTabs, Dashboard, Tables, Broadcast Studio)
├── ui_theme.py            # Minimal Granite Monochrome themes (Light, Dark, Modern Dark, System)
├── dialogs.py             # Tournament, Player, Import, Manual Pairing, Player Details, Dashboard dialogs
├── models.py              # Data models, FIDE B.02 rating engine, Art. 16 unplayed round classification
├── pairing.py             # FIDE C.04.3 Dutch Swiss, C.04.5 Baku, C.05 Berger, C.04.4 Team Swiss
├── javafo_engine.py       # Optional external FIDE JaVaFo (javafo.jar) integration
├── tiebreak.py            # FIDE C.07 tie-break engine, TPR, Team Standings
├── tournament_io.py       # JSON/SWT, Excel, HTML, TRF16, A4 PDF reports, Category Prize engine
├── web_server.py          # Thread-safe HTTP/1.1 + JSON live broadcast server & glassmorphism UI
├── database.py            # SQLite auto-save tournament persistence (~/SCTM_Data/tournaments.db)
├── qr_utils.py            # Pure-Python QR generator (PNG/QPixmap/Data URI)
├── i18n.py                # Runtime Turkish / English localization
├── test_suite_all.py      # Comprehensive FIDE, security, UI, and regression test suite
├── test_tiebreak.py       # Tie-break & unplayed round verification tests
└── packaging/             # RPM spec, Arch PKGBUILD, and PyInstaller build scripts
```

---

## Testing & Building

### Run Test Suites
```bash
QT_QPA_PLATFORM=offscreen python test_suite_all.py
python test_tiebreak.py
```

### Build Standalone Binaries
- **Windows (`.exe`):** Run `build.bat`
- **Linux (Binary + `.rpm`):** Run `./build_linux.sh`
- **CI/CD:** GitHub Actions (`.github/workflows/release.yml`) runs the full headless FIDE & security test suite on every push/PR and automatically builds & publishes Windows `.exe` and Linux `.rpm` assets on `v*` tags.

---

## License

Licensed under the **GNU General Public License v3.0** — see [LICENSE](LICENSE) for full details.

## Author

**Emir Cica ([@DrXendria](https://github.com/DrXendria))** — *Elite Chess Tournament Manager*
