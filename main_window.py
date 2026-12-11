"""

Main window for Elite Chess Tournament Manager.

"""

import os

import sys

import socket

import subprocess

import shutil

import urllib.request

import re
import json
import uuid
import webbrowser

from PyQt6.QtWidgets import (
    QMainWindow, QTabWidget, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QPushButton, QLabel, QComboBox, QStatusBar, QMenuBar, QMenu,
    QFileDialog, QMessageBox, QDialog, QToolBar, QLineEdit, QGroupBox,
    QFormLayout, QApplication, QSpinBox, QCheckBox, QTextEdit, QTextBrowser, QStyle,
    QFrame, QScrollArea, QProgressBar, QGridLayout, QSizePolicy
)

from PyQt6.QtCore import Qt, QSize, QTimer, QThread, pyqtSignal, QSettings, QUrl, QEvent

from PyQt6.QtGui import QAction, QIcon, QFont, QKeySequence, QColor, QPixmap, QPainter, QPainterPath, QDesktopServices



class TunnelReader(QThread):
    """Background thread to read cloudflared output, wait for edge registration & DNS readiness, then emit URL."""
    url_found = pyqtSignal(str)
    log_received = pyqtSignal(str)
    process_exited = pyqtSignal(int)

    def __init__(self, process):
        super().__init__()
        self.process = process
        self._url_emitted = False

    def _wait_and_emit_ready(self, url: str):
        import time, ssl, urllib.request, urllib.parse
        self.log_received.emit("<b>✓ Tünel kenar sunucuya bağlandı.</b> DNS ve erişim doğrulanıyor...")
        # Wait 4s before first DNS query so OS resolver never caches premature NXDOMAIN
        time.sleep(4)
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ctx = ssl.create_default_context()
        host = urllib.parse.urlparse(url).hostname or ""
        for _ in range(6):
            if self.process.poll() is not None:
                return
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "EliteChess/3.0.1"})
                with urllib.request.urlopen(req, timeout=4, context=ctx) as resp:
                    if resp.status < 500:
                        self.log_received.emit("<b>✓ Canlı yayın linki doğrulandı ve erişime hazır!</b>")
                        self.url_found.emit(url)
                        return
            except Exception:
                # Fallback: if DNS already resolves cleanly but local SSL proxy blocks loopback
                if host:
                    try:
                        socket.getaddrinfo(host, 443)
                        time.sleep(2)
                        self.log_received.emit("<b>✓ DNS yayılımı tamamlandı, canlı yayın linki hazır!</b>")
                        self.url_found.emit(url)
                        return
                    except Exception:
                        pass
            time.sleep(2)
        if self.process.poll() is None:
            self.url_found.emit(url)

    def run(self):
        import threading
        pending_url = None
        try:
            while True:
                line = self.process.stdout.readline()
                if not line:
                    break

                clean_line = re.sub(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])', '', line).strip()
                if not clean_line:
                    continue

                self.log_received.emit(clean_line)

                if self._url_emitted:
                    continue

                if pending_url is None and "https://" in clean_line:
                    match = re.search(
                        r'(https://[a-zA-Z0-9._-]+\.(?:trycloudflare\.com|lhr\.life|localhost\.run|serveo\.net|ngrok-free\.app|ngrok\.io))',
                        clean_line
                    )
                    if match:
                        pending_url = match.group(1).rstrip('.,)')
                        self.log_received.emit("<b>✓ Link Tespit Edildi.</b> Cloudflare tünel bağlantısı kuruluyor...")

                if pending_url and ("Registered tunnel connection" in clean_line or "trycloudflare.com" not in pending_url):
                    self._url_emitted = True
                    threading.Thread(
                        target=self._wait_and_emit_ready,
                        args=(pending_url,),
                        daemon=True,
                    ).start()
        except Exception:
            pass
        finally:
            try:
                rc = self.process.wait(timeout=2)
            except Exception:
                rc = self.process.poll()
            self.process_exited.emit(rc if rc is not None else -1)


class CloudflareDownloader(QThread):
    finished = pyqtSignal(str)
    progress = pyqtSignal(int)
    error = pyqtSignal(str)

    @staticmethod
    def resolve_download_spec(sys_name: str, arch: str) -> tuple[str, str, bool]:
        """Return (download_url, binary_filename, is_tgz) for Windows, Linux, or macOS."""
        s = (sys_name or "").lower()
        a = (arch or "").lower()
        base = "https://github.com/cloudflare/cloudflared/releases/latest/download"
        if s == "windows":
            if a in ("x86", "i386", "i686"):
                return (f"{base}/cloudflared-windows-386.exe", "cloudflared.exe", False)
            return (f"{base}/cloudflared-windows-amd64.exe", "cloudflared.exe", False)
        if s == "linux":
            if a in ("aarch64", "arm64"):
                return (f"{base}/cloudflared-linux-arm64", "cloudflared", False)
            if a.startswith("arm"):
                return (f"{base}/cloudflared-linux-arm", "cloudflared", False)
            return (f"{base}/cloudflared-linux-amd64", "cloudflared", False)
        if s == "darwin":
            if a in ("aarch64", "arm64"):
                return (f"{base}/cloudflared-darwin-arm64.tgz", "cloudflared", True)
            return (f"{base}/cloudflared-darwin-amd64.tgz", "cloudflared", True)
        raise RuntimeError(f"Otomatik cloudflared indirme bu platformda desteklenmiyor: {sys_name} ({arch})")

    @staticmethod
    def _verify_executable(path: str) -> bool:
        """Run `<path> --version` cleanly on Windows/Linux/macOS to confirm the binary actually works."""
        try:
            kwargs = dict(capture_output=True, text=True, timeout=12, shell=False)
            if os.name == "nt":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.run([path, "--version"], **kwargs)
            return proc.returncode == 0
        except Exception:
            return False

    def _download_with_urllib(self, url: str, tmp_path: str):
        import ssl
        try:
            import certifi
            ssl_ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ssl_ctx = ssl.create_default_context()

        req = urllib.request.Request(url, headers={"User-Agent": "EliteChess/3.0.1"})
        with urllib.request.urlopen(req, timeout=120, context=ssl_ctx) as response, open(tmp_path, "wb") as out_file:
            total = int(response.headers.get("Content-Length") or 0)
            downloaded = 0
            last_pct = -1
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                out_file.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    pct = min(99, int(downloaded * 100 / total))
                    if pct != last_pct:
                        last_pct = pct
                        self.progress.emit(pct)

    @staticmethod
    def _download_with_os_tool(url: str, tmp_path: str, sys_name: str):
        """Fallback to OS-native curl / PowerShell which automatically trust system CA stores & proxies."""
        kwargs = dict(capture_output=True, text=True, timeout=180, shell=False)
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        curl_bin = shutil.which("curl.exe" if os.name == "nt" else "curl")
        if curl_bin:
            proc = subprocess.run(
                [curl_bin, "-fSL", "--retry", "2", "--connect-timeout", "20", "-o", tmp_path, url],
                **kwargs,
            )
            if proc.returncode == 0 and os.path.isfile(tmp_path) and os.path.getsize(tmp_path) >= 1_000_000:
                return

        if sys_name.lower() == "windows":
            ps_bin = shutil.which("powershell.exe") or shutil.which("powershell")
            if ps_bin:
                ps_cmd = (
                    "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; "
                    f"Invoke-WebRequest -Uri '{url}' -OutFile '{tmp_path}' -UseBasicParsing"
                )
                proc = subprocess.run([ps_bin, "-NoProfile", "-Command", ps_cmd], **kwargs)
                if proc.returncode == 0 and os.path.isfile(tmp_path) and os.path.getsize(tmp_path) >= 1_000_000:
                    return

        raise RuntimeError("Sistem indirme aracı (curl/PowerShell) ile cloudflared indirilemedi.")

    def run(self):
        tmp_path = None
        try:
            import platform, stat, tarfile
            sys_name = platform.system()
            arch = platform.machine()
            url, bin_name, is_tgz = self.resolve_download_spec(sys_name, arch)

            bin_dir = os.path.join(os.path.expanduser("~"), "SCTM_Data", "bin")
            os.makedirs(bin_dir, exist_ok=True)
            target = os.path.join(bin_dir, bin_name)
            tmp_path = os.path.join(bin_dir, f"{bin_name}.download.tmp")

            try:
                self._download_with_urllib(url, tmp_path)
            except Exception as urllib_err:
                # Fallback to OS-native curl / PowerShell (handles Windows/macOS Keychain & proxies)
                self.progress.emit(25)
                try:
                    self._download_with_os_tool(url, tmp_path, sys_name)
                    self.progress.emit(95)
                except Exception as os_err:
                    raise RuntimeError(f"İndirme başarısız ({urllib_err} / {os_err})")

            if is_tgz:
                extracted_tmp = os.path.join(bin_dir, f"{bin_name}.extract.tmp")
                with tarfile.open(tmp_path, "r:gz") as tf:
                    member = next((m for m in tf.getmembers() if m.isfile() and os.path.basename(m.name) == "cloudflared"), None)
                    if not member:
                        raise RuntimeError("macOS cloudflared arşivi içinde çalıştırılabilir dosya bulunamadı.")
                    src = tf.extractfile(member)
                    with open(extracted_tmp, "wb") as out_f:
                        shutil.copyfileobj(src, out_f)
                os.remove(tmp_path)
                tmp_path = extracted_tmp

            if os.path.getsize(tmp_path) < 1_000_000:
                raise RuntimeError("İndirilen cloudflared dosyası eksik veya bozuk görünüyor.")

            os.replace(tmp_path, target)
            tmp_path = None

            if os.name != "nt":
                st = os.stat(target)
                os.chmod(target, st.st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
                if sys_name.lower() == "darwin":
                    try:
                        subprocess.run(["xattr", "-d", "com.apple.quarantine", target], capture_output=True)
                    except Exception:
                        pass

            if not self._verify_executable(target):
                try:
                    os.remove(target)
                except Exception:
                    pass
                raise RuntimeError("İndirilen cloudflared çalıştırılamadı (mimari veya güvenlik engeli).")

            self.progress.emit(100)
            self.finished.emit(target)
        except Exception as e:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            self.error.emit(str(e))


from models import (
    Tournament, Player, Team, Match, Round, MatchResult,
    TournamentType, TieBreakType, Title, turkish_sort_key
)
from pairing import generate_pairings, swap_match_colors
from tiebreak import calculate_all_standings, calculate_team_standings
from tournament_io import save_tournament, load_tournament, export_html, export_excel, export_trf, export_pdf_report
from qr_utils import generate_qr_pixmap, generate_qr_data_uri
from i18n import tr, set_lang, load_saved_lang
from build_info import APP_VERSION, get_short_commit
from updater import UpdateCheckThread, UpdateDialog, UpdateInfo

from dialogs import (
    TournamentDialog, PlayerDialog, TeamDialog, FideSearchDialog,
    PlayerListImportDialog, PlayerDetailsDialog, DashboardDialog,
    UnpairedPlayersDialog, ManualPairingDialog, CategoryPrizesDialog
)

# --- MERGED FROM widgets.py ---

class StandingsTable(QTableWidget):

    """Sortable standings table with tie-break columns."""



    def __init__(self, parent=None):

        super().__init__(parent)

        self.setAlternatingRowColors(True)

        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        self.setSortingEnabled(False)

        self.verticalHeader().setVisible(False)

        self.horizontalHeader().setStretchLastSection(True)



    def update_standings(self, standings: list[dict], tournament: Tournament):

        """Populate the table with standings data."""

        tb_types = tournament.tiebreak_order

        base_cols = ["Sıra", "No", "Ünvan", "İsim", "Rating", "Kulüp", "Puan"]

        tb_cols = [tb.value for tb in tb_types]

        all_cols = base_cols + tb_cols



        self.setColumnCount(len(all_cols))

        self.setHorizontalHeaderLabels(all_cols)

        self.setRowCount(len(standings))



        for row, entry in enumerate(standings):

            p = entry["player"]

            col = 0



            # Rank

            item = QTableWidgetItem(str(entry["rank"]))

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.setItem(row, col, item)

            col += 1



            # Player number

            idx = tournament.players.index(p) + 1 if p in tournament.players else 0

            item = QTableWidgetItem(str(idx))

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.setItem(row, col, item)

            col += 1



            # Title

            item = QTableWidgetItem(p.display_title)

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            if p.display_title in ("GM", "WGM"):

                item.setForeground(QColor("#f59e0b"))

            elif p.display_title in ("IM", "WIM"):

                item.setForeground(QColor("#8b5cf6"))

            elif p.display_title in ("FM", "WFM"):

                item.setForeground(QColor("#10b981"))

            self.setItem(row, col, item)

            col += 1



            # Name

            item = QTableWidgetItem(p.full_name)

            font = item.font()

            if entry["rank"] <= 3:

                font.setBold(True)

                item.setFont(font)

            self.setItem(row, col, item)

            col += 1



            # Rating

            item = QTableWidgetItem(str(p.rating) if p.rating > 0 else "—")

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.setItem(row, col, item)

            col += 1



            # Club

            self.setItem(row, col, QTableWidgetItem(p.club))

            col += 1



            # Score

            score_item = QTableWidgetItem(f"{entry['score']:.1f}")

            score_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            score_font = score_item.font()

            score_font.setBold(True)

            score_item.setFont(score_font)

            self.setItem(row, col, score_item)

            col += 1



            # Tiebreaks

            for tb in tb_types:

                val = entry["tiebreaks"].get(tb, 0)

                tb_item = QTableWidgetItem(f"{val:.1f}" if isinstance(val, float) else str(val))

                tb_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                self.setItem(row, col, tb_item)

                col += 1



        # Resize columns

        self.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        for i in range(len(all_cols)):

            if i != 3:

                self.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)





class PairingTable(QTableWidget):

    """Pairing/results table for a single round."""



    result_changed = pyqtSignal()



    def __init__(self, parent=None):

        super().__init__(parent)

        self.setAlternatingRowColors(True)

        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.verticalHeader().setVisible(False)

        self.horizontalHeader().setStretchLastSection(False)

        self._tournament = None
        self._round = None
        self.cellClicked.connect(self._on_cell_clicked)



    def load_round(self, tournament: Tournament, rnd):

        """Load round data into the table."""

        self._tournament = tournament

        self._round = rnd



        # Calculate scores before this round

        scores = {p.id: 0.0 for p in tournament.players}

        for r in tournament.rounds:
            if r.round_number >= rnd.round_number:
                continue

            for m in r.matches:

                if m.is_bye:

                    if m.result == MatchResult.HALF_POINT_BYE:

                        scores[m.white_id] = scores.get(m.white_id, 0.0) + 0.5

                    elif m.result != MatchResult.ZERO_POINT_BYE and m.result != MatchResult.NONE:

                        scores[m.white_id] = scores.get(m.white_id, 0.0) + 1.0

                else:

                    if m.result == MatchResult.WHITE_WIN or m.result == MatchResult.BLACK_FORFEIT:

                        scores[m.white_id] = scores.get(m.white_id, 0.0) + 1.0

                    elif m.result == MatchResult.BLACK_WIN or m.result == MatchResult.WHITE_FORFEIT:

                        scores[m.black_id] = scores.get(m.black_id, 0.0) + 1.0

                    elif m.result == MatchResult.DRAW:

                        scores[m.white_id] = scores.get(m.white_id, 0.0) + 0.5

                        scores[m.black_id] = scores.get(m.black_id, 0.0) + 0.5



        columns = ["Masa", "No", "Beyaz", "Rtg", "Puan", "Sonuç", "Puan", "Rtg", "Siyah", "No"]

        self.setColumnCount(len(columns))

        self.setHorizontalHeaderLabels(columns)

        self.setRowCount(len(rnd.matches))



        for row, match in enumerate(rnd.matches):

            col = 0



            # Board

            item = QTableWidgetItem(str(match.board))

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)

            col += 1



            # White number

            wp = tournament.get_player_by_id(match.white_id)

            w_idx = tournament.players.index(wp) + 1 if wp and wp in tournament.players else 0

            item = QTableWidgetItem(str(w_idx))

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)

            col += 1



            # White name

            w_name = wp.full_name if wp else match.white_id

            item = QTableWidgetItem(w_name)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)

            col += 1



            # White rating

            w_rtg = str(wp.rating) if wp and wp.rating > 0 else "—"

            item = QTableWidgetItem(w_rtg)

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)

            col += 1



            # White score

            w_score = f"{scores.get(wp.id, 0.0):g}" if wp else "0"

            item = QTableWidgetItem(w_score)

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)

            col += 1



            # Result combo

            if match.is_bye:
                if match.result == MatchResult.NONE:
                    match.result = MatchResult.BYE
                if match.result == MatchResult.HALF_POINT_BYE:
                    bye_txt = "½ - 0 (½ Bye) ✅"
                elif match.result == MatchResult.ZERO_POINT_BYE:
                    bye_txt = "0 - 0 (0 Bye)"
                else:
                    bye_txt = "1 - 0 (Bye) ✅"
                item = QTableWidgetItem(bye_txt)

                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

                item.setBackground(QColor("#dcfce7")) # Light green

                item.setForeground(QColor("#166534")) # Dark green

                self.setItem(row, col, item)

            else:

                combo = QComboBox()
                combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                combo.setProperty("match_row", row)
                combo.installEventFilter(self)

                combo.addItem("—", MatchResult.NONE)

                combo.addItem("1 - 0", MatchResult.WHITE_WIN)

                combo.addItem("½ - ½", MatchResult.DRAW)

                combo.addItem("0 - 1", MatchResult.BLACK_WIN)

                combo.addItem("1 - 0 (f)", MatchResult.BLACK_FORFEIT)

                combo.addItem("0 - 1 (f)", MatchResult.WHITE_FORFEIT)

                combo.addItem("0 - 0 (f)", MatchResult.DOUBLE_FORFEIT)

                combo.addItem("½ bye", MatchResult.HALF_POINT_BYE)

                combo.addItem("0 bye", MatchResult.ZERO_POINT_BYE)



                idx = combo.findData(match.result)

                if idx >= 0:

                    combo.setCurrentIndex(idx)



                combo.currentIndexChanged.connect(

                    lambda _, r=row: self._on_result_changed(r)

                )

                self.setCellWidget(row, col, combo)

            col += 1



            # Black prep

            bp = tournament.get_player_by_id(match.black_id) if match.black_id != "BYE" else None



            # Black score

            b_score = f"{scores.get(bp.id, 0.0):g}" if bp else "0"

            item = QTableWidgetItem(b_score if match.black_id != "BYE" else "—")

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)

            col += 1



            # Black rating

            b_rtg = str(bp.rating) if bp and bp.rating > 0 else "—"

            item = QTableWidgetItem(b_rtg if match.black_id != "BYE" else "—")

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)

            col += 1



            # Black name

            b_name = bp.full_name if bp else ("BYE" if match.black_id == "BYE" else match.black_id)

            item = QTableWidgetItem(b_name)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)

            col += 1



            # Black number

            b_idx = tournament.players.index(bp) + 1 if bp and bp in tournament.players else 0

            item = QTableWidgetItem(str(b_idx) if b_idx > 0 else "—")

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.setItem(row, col, item)



        # ─── Unpaired Players Section ───

        paired_ids = set()

        for m in rnd.matches:

            paired_ids.add(m.white_id)

            if m.black_id != "BYE":

                paired_ids.add(m.black_id)

        

        unpaired = [p for p in tournament.players if p.id not in paired_ids]

        

        if unpaired:

            start_row = len(rnd.matches)

            self.setRowCount(start_row + 1 + len(unpaired))

            

            # Separator Row

            sep_row = start_row

            sep_item = QTableWidgetItem("─── Eşleşmeyen / Çekilen Sporcular ───")

            sep_item.setFlags(Qt.ItemFlag.ItemIsEnabled)

            sep_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            

            # Theme-aware styling (Using more neutral colors)

            sep_item.setBackground(QColor(128, 128, 128, 40)) # Translucent gray

            font = QFont()

            font.setBold(True)

            font.setPointSize(9)

            sep_item.setFont(font)

            

            self.setSpan(sep_row, 0, 1, self.columnCount())

            self.setItem(sep_row, 0, sep_item)

            

            for i, p in enumerate(unpaired):

                row = start_row + 1 + i

                

                # Apply background that matches the theme better

                bg_color = self.palette().alternateBase().color() if i % 2 == 0 else self.palette().base().color()

                

                # Helper to set items correctly

                def set_ui_item(c, text, flags=Qt.ItemFlag.ItemIsEnabled, align=Qt.AlignmentFlag.AlignCenter):

                    it = QTableWidgetItem(text)

                    it.setFlags(flags)

                    it.setTextAlignment(align)

                    it.setBackground(bg_color)

                    self.setItem(row, c, it)

                    return it



                set_ui_item(1, str(tournament.players.index(p) + 1))

                name_it = set_ui_item(2, p.full_name if p.is_active else f"{p.full_name} (Ayrıldı)", align=Qt.AlignmentFlag.AlignLeft)

                if not p.is_active: name_it.setForeground(QColor("gray"))

                set_ui_item(3, str(p.rating))

                set_ui_item(4, f"{scores.get(p.id, 0.0):g}")

                

                # Result Combo
                combo = QComboBox()
                combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                combo.p_id = p.id

                combo.addItem("— (0 Puan)", MatchResult.ZERO_POINT_BYE)

                combo.addItem("½ Bye", MatchResult.HALF_POINT_BYE)

                combo.addItem("1 Bye (Manuel)", MatchResult.BYE)

                combo.currentIndexChanged.connect(lambda _, p_id=p.id: self._on_unpaired_result_changed(p_id))

                self.setCellWidget(row, 5, combo)

                

                # Fill empty cells for BG consistency

                for c in [0, 6, 7, 8, 9]:

                    it = QTableWidgetItem("")

                    it.setFlags(Qt.ItemFlag.ItemIsEnabled)

                    it.setBackground(bg_color)

                    self.setItem(row, c, it)



        # Resize

        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        self.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)

        for i in [0, 1, 3, 4, 5, 6, 7, 9]:
            self.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)

        # Auto-select first playable match row so arbiter can start typing 1-8 immediately
        first_row = self._find_next_match_row(-1)
        if first_row >= 0:
            self.setCurrentCell(first_row, 0)
            self.selectRow(first_row)
            self.setFocus()



    def eventFilter(self, obj, event):
        """When the arbiter clicks a result dropdown on any match row, immediately sync selection to that row."""
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QComboBox):
            m_row = obj.property("match_row")
            if m_row is not None and self._is_playable_match_row(int(m_row)):
                self._select_and_focus_row(int(m_row))
        return super().eventFilter(obj, event)

    def _on_cell_clicked(self, row: int, col: int):
        """Clicking any cell on a playable match row selects & focuses it for immediate rapid 1-8 entry."""
        if self._is_playable_match_row(row):
            self._select_and_focus_row(row)
            self.setFocus()

    def _on_result_changed(self, row: int):
        if not self._round or row >= len(self._round.matches):
            return
        combo = self.cellWidget(row, 5)
        if combo:
            self._round.matches[row].result = combo.currentData()
            # Keep active rapid-entry row synced if changed via mouse dropdown
            if self._is_playable_match_row(row) and self.currentRow() != row:
                self._select_and_focus_row(row)
            self.result_changed.emit()



    def _on_unpaired_result_changed(self, player_id: str):

        if not self._round or not self._tournament:

            return

            

        # Find which row this player is in

        for row in range(self.rowCount()):

            combo = self.cellWidget(row, 5)

            if combo and self.item(row, 2) and player_id in [p.id for p in self._tournament.players if p.full_name in self.item(row, 2).text()]:

                res = combo.currentData()

                

                # Update or create a bye match for this player

                existing = None

                for m in self._round.matches:

                    if m.white_id == player_id and m.black_id == "BYE":

                        existing = m

                        break

                

                if existing:

                    existing.result = res

                else:

                    new_match = Match(

                        board=len(self._round.matches) + 1,

                        white_id=player_id,

                        black_id="BYE",

                        result=res

                    )

                    self._round.matches.append(new_match)

                

                self.result_changed.emit()

                break



    def get_updated_matches(self) -> list[Match]:

        if not self._round:

            return []

        return self._round.matches



    def _is_playable_match_row(self, row: int) -> bool:
        max_match_rows = len(self._round.matches) if self._round else 0
        return 0 <= row < min(max_match_rows, self.rowCount()) and self.cellWidget(row, 5) is not None

    def _find_next_match_row(self, after_row: int) -> int:
        """Return next row index strictly after `after_row` that has a playable match result combo."""
        max_match_rows = len(self._round.matches) if self._round else 0
        limit = min(max_match_rows, self.rowCount())
        for r in range(max(0, after_row + 1), limit):
            if self.cellWidget(r, 5) is not None:
                return r
        return -1

    def _find_prev_match_row(self, before_row: int) -> int:
        """Return previous row index strictly before `before_row` that has a playable match result combo."""
        max_match_rows = len(self._round.matches) if self._round else 0
        start = min(before_row - 1, max_match_rows - 1, self.rowCount() - 1)
        for r in range(start, -1, -1):
            if self.cellWidget(r, 5) is not None:
                return r
        return -1

    def _find_next_undecided_row(self, after_row: int = -1) -> int:
        """Return next playable match row with MatchResult.NONE after `after_row`, wrapping around to top."""
        if not self._round:
            return -1
        limit = min(len(self._round.matches), self.rowCount())
        if limit <= 0:
            return -1
        start = (after_row + 1) % limit if after_row >= 0 else 0
        for offset in range(limit):
            r = (start + offset) % limit
            if self.cellWidget(r, 5) is not None and self._round.matches[r].result == MatchResult.NONE:
                return r
        return -1

    def _select_and_focus_row(self, row: int):
        if 0 <= row < self.rowCount():
            self.clearSelection()
            self.setCurrentCell(row, 0)
            self.selectRow(row)
            it = self.item(row, 0)
            if it:
                self.scrollToItem(it, QAbstractItemView.ScrollHint.EnsureVisible)

    def keyPressEvent(self, event):
        key = event.key()
        text = event.text().strip()

        # Map both top-row and Numpad keys
        result_map = {
            Qt.Key.Key_1: MatchResult.WHITE_WIN,       # 1 - 0
            Qt.Key.Key_2: MatchResult.DRAW,            # ½ - ½
            Qt.Key.Key_3: MatchResult.BLACK_WIN,       # 0 - 1
            Qt.Key.Key_4: MatchResult.BLACK_FORFEIT,   # 1 - 0 (f)
            Qt.Key.Key_5: MatchResult.WHITE_FORFEIT,   # 0 - 1 (f)
            Qt.Key.Key_6: MatchResult.DOUBLE_FORFEIT,  # 0 - 0 (f)
            Qt.Key.Key_7: MatchResult.HALF_POINT_BYE,  # ½ bye
            Qt.Key.Key_8: MatchResult.ZERO_POINT_BYE,  # 0 bye
        }
        text_map = {
            "1": MatchResult.WHITE_WIN,
            "2": MatchResult.DRAW,
            "3": MatchResult.BLACK_WIN,
            "4": MatchResult.BLACK_FORFEIT,
            "5": MatchResult.WHITE_FORFEIT,
            "6": MatchResult.DOUBLE_FORFEIT,
            "7": MatchResult.HALF_POINT_BYE,
            "8": MatchResult.ZERO_POINT_BYE,
        }

        row = self.currentRow()

        # Up / Down / Home / Tab navigation strictly across playable match rows (never trapped in unpaired section)
        if key == Qt.Key.Key_Home:
            first_row = self._find_next_match_row(-1)
            if first_row >= 0:
                self._select_and_focus_row(first_row)
            return

        if key == Qt.Key.Key_Tab:
            target = self._find_next_undecided_row(row if self._is_playable_match_row(row) else -1)
            if target >= 0:
                self._select_and_focus_row(target)
            return

        if key == Qt.Key.Key_Up:
            prev_row = self._find_prev_match_row(row if row >= 0 else self.rowCount())
            if prev_row >= 0:
                self._select_and_focus_row(prev_row)
            return

        if key == Qt.Key.Key_Down:
            if not self._is_playable_match_row(row):
                next_row = self._find_next_match_row(-1)
            else:
                next_row = self._find_next_match_row(row)
            if next_row >= 0:
                self._select_and_focus_row(next_row)
            return

        # If focus/selection was accidentally on a BYE or unpaired row below, auto-recover to first undecided match
        if not self._is_playable_match_row(row):
            row = self._find_next_undecided_row(-1)
            if row < 0:
                row = self._find_next_match_row(-1)
            if row >= 0:
                self._select_and_focus_row(row)

        if self._is_playable_match_row(row):
            # Backspace: step back to previous match row for instant typo correction
            if key == Qt.Key.Key_Backspace:
                prev_row = self._find_prev_match_row(row)
                if prev_row >= 0:
                    self._select_and_focus_row(prev_row)
                return

            # 0 or Delete: clear result on current row (stays on row so you can type right key)
            if key in (Qt.Key.Key_0, Qt.Key.Key_Delete) or text == "0":
                combo = self.cellWidget(row, 5)
                if combo:
                    idx = combo.findData(MatchResult.NONE)
                    if idx >= 0:
                        combo.setCurrentIndex(idx)
                return

            target_res = result_map.get(key) or text_map.get(text)
            if target_res is not None:
                combo = self.cellWidget(row, 5)
                if combo:
                    idx = combo.findData(target_res)
                    if idx >= 0:
                        combo.setCurrentIndex(idx)
                # Advance smoothly to next playable match row; if at bottom, wrap back to first undecided match above!
                next_row = self._find_next_match_row(row)
                if next_row < 0:
                    next_row = self._find_next_undecided_row(-1)
                if next_row >= 0:
                    self._select_and_focus_row(next_row)
                return

        super().keyPressEvent(event)





class CrossTableWidget(QTableWidget):

    """Cross-table (Çapraz Tablo) view for the tournament."""



    def __init__(self, parent=None):

        super().__init__(parent)

        self.setAlternatingRowColors(True)

        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        self.setSortingEnabled(False)

        self.verticalHeader().setVisible(False)

        self.horizontalHeader().setStretchLastSection(True)



    def update_table(self, standings: list[dict], tournament: Tournament):

        if not standings or not tournament.players:

            self.setRowCount(0)

            self.setColumnCount(0)

            return



        rounds_count = tournament.num_rounds

        base_cols = ["Sıra", "No", "İsim", "Rtg"]

        round_cols = [f"R{i+1}" for i in range(rounds_count)]

        end_cols = ["Puan"]

        tb_cols = [tb.value for tb in tournament.tiebreak_order]

        

        all_cols = base_cols + round_cols + end_cols + tb_cols

        

        self.setColumnCount(len(all_cols))

        self.setHorizontalHeaderLabels(all_cols)

        self.setRowCount(len(standings))

        

        # O(N) lookup for player starting number (No)

        player_to_no = {

            p.id: idx + 1 for idx, p in enumerate(tournament.players)

        }

        

        # O(N) lookup for player rank (Sıralama)

        player_to_rank = {

            entry["player"].id: entry["rank"] for entry in standings

        }

        

        for row, entry in enumerate(standings):

            p = entry["player"]

            col = 0

            

            # Sıra

            item = QTableWidgetItem(str(entry["rank"]))

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.setItem(row, col, item)

            col += 1

            

            # No

            p_no = player_to_no.get(p.id, 0)

            item = QTableWidgetItem(str(p_no))

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.setItem(row, col, item)

            col += 1

            

            # İsim

            item = QTableWidgetItem(p.full_name)

            if entry["rank"] <= 3:

                font = item.font()

                font.setBold(True)

                item.setFont(font)

            self.setItem(row, col, item)

            col += 1

            

            # Rtg

            item = QTableWidgetItem(str(p.rating) if p.rating > 0 else "—")

            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.setItem(row, col, item)

            col += 1

            

            # Turlar

            for r in range(1, rounds_count + 1):

                match_text = "—"

                rnd = next((x for x in tournament.rounds if x.round_number == r), None)
                if rnd:
                    for m in rnd.matches:
                        if m.white_id == p.id:
                            if m.is_bye:
                                if m.result == MatchResult.HALF_POINT_BYE:
                                    match_text = "½ BYE"
                                elif m.result == MatchResult.ZERO_POINT_BYE:
                                    match_text = "-0"
                                else:
                                    match_text = "+1 BYE"
                            else:
                                opp_no = player_to_rank.get(m.black_id, "?")
                                res = "*"
                                if m.result == MatchResult.WHITE_WIN: res = "1"
                                elif m.result == MatchResult.DRAW: res = "½"
                                elif m.result == MatchResult.BLACK_WIN: res = "0"
                                elif m.result == MatchResult.BLACK_FORFEIT: res = "+ (f)"
                                elif m.result == MatchResult.WHITE_FORFEIT: res = "- (f)"
                                elif m.result == MatchResult.DOUBLE_FORFEIT: res = "- (f)"
                                match_text = f"{opp_no}w{res}"
                            break
                        elif m.black_id == p.id:
                            opp_no = player_to_rank.get(m.white_id, "?")
                            res = "*"
                            if m.result == MatchResult.BLACK_WIN: res = "1"
                            elif m.result == MatchResult.DRAW: res = "½"
                            elif m.result == MatchResult.WHITE_WIN: res = "0"
                            elif m.result == MatchResult.WHITE_FORFEIT: res = "+ (f)"
                            elif m.result == MatchResult.BLACK_FORFEIT: res = "- (f)"
                            elif m.result == MatchResult.DOUBLE_FORFEIT: res = "- (f)"
                            match_text = f"{opp_no}b{res}"
                            break

                item = QTableWidgetItem(match_text)

                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                self.setItem(row, col, item)

                col += 1

                

            # Puan

            score_item = QTableWidgetItem(f"{entry['score']:.1f}")

            score_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            score_font = score_item.font()

            score_font.setBold(True)

            score_item.setFont(score_font)

            self.setItem(row, col, score_item)

            col += 1

            

            # Eşitlik Bozmalar

            for tb in tournament.tiebreak_order:

                val = entry["tiebreaks"].get(tb, 0)

                tb_item = QTableWidgetItem(f"{val:.1f}" if isinstance(val, float) else str(val))

                tb_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                self.setItem(row, col, tb_item)

                col += 1



        # Resize columns

        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        for i in range(len(all_cols)):

            if i != 2:

                self.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)

# --- END MERGED ---



from ui_theme import AppTheme, get_stylesheet, detect_system_theme

from database import init_db, save_tournament_to_db, load_tournament_from_db

from web_server import LiveServerThread





def resource_path(relative_path):

    """ Get absolute path to resource, works for dev and for PyInstaller """

    try:

        # PyInstaller creates a temp folder and stores path in _MEIPASS

        base_path = sys._MEIPASS

    except Exception:

        base_path = os.path.abspath(".")



    return os.path.join(base_path, relative_path)


_ICON_TINT_COLOR = "#f3f4f6"


def _tinted_svg_icon(svg_path: str, color_hex: str) -> QIcon:
    """Render an SVG icon tinted cleanly to color_hex across Normal/Active/Selected/Disabled modes."""
    base_icon = QIcon(svg_path)
    if base_icon.isNull():
        return QIcon()

    def make_tinted(pm: QPixmap, hex_col: str) -> QPixmap:
        tinted = QPixmap(pm.size())
        tinted.setDevicePixelRatio(pm.devicePixelRatio())
        tinted.fill(Qt.GlobalColor.transparent)
        painter = QPainter(tinted)
        painter.drawPixmap(0, 0, pm)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(tinted.rect(), QColor(hex_col))
        painter.end()
        return tinted

    result = QIcon()
    for sz in (16, 18, 20, 24, 32):
        pm = base_icon.pixmap(sz, sz)
        if pm.isNull():
            continue
        crisp = make_tinted(pm, color_hex)
        dim = make_tinted(pm, "#6b7280")
        result.addPixmap(crisp, QIcon.Mode.Normal, QIcon.State.Off)
        result.addPixmap(crisp, QIcon.Mode.Normal, QIcon.State.On)
        result.addPixmap(crisp, QIcon.Mode.Active, QIcon.State.Off)
        result.addPixmap(crisp, QIcon.Mode.Active, QIcon.State.On)
        result.addPixmap(crisp, QIcon.Mode.Selected, QIcon.State.Off)
        result.addPixmap(crisp, QIcon.Mode.Selected, QIcon.State.On)
        result.addPixmap(dim, QIcon.Mode.Disabled, QIcon.State.Off)
    return result if not result.isNull() else base_icon


def get_app_icon(theme_names, standard_pixmap=None, local_svg=None, color=None) -> QIcon:
    """Prefer uniform bundled monochrome SVG icons first for consistent minimal styling,
    tinted automatically to the active Light/Dark granite theme."""
    if isinstance(theme_names, str):
        theme_names = [theme_names]

    tint = color or _ICON_TINT_COLOR

    # 1. Prefer bundled local vector SVG icons for uniform monochrome look
    svg_candidates = []
    if local_svg:
        svg_candidates.append(local_svg)
    for name in theme_names:
        svg_candidates.append(f"{name}.svg")

    for svg_file in svg_candidates:
        local_path = resource_path(os.path.join("resources", "icons", svg_file))
        if os.path.exists(local_path):
            icon = _tinted_svg_icon(local_path, tint)
            if not icon.isNull():
                return icon

    # 2. Try system icon theme
    for name in theme_names:
        if QIcon.hasThemeIcon(name):
            icon = QIcon.fromTheme(name)
            if not icon.isNull():
                return icon

    # 3. Try Qt standard pixmap
    if standard_pixmap is not None:
        style = QApplication.style()
        if style:
            icon = style.standardIcon(standard_pixmap)
            if not icon.isNull():
                return icon

    return QIcon()






class MainWindow(QMainWindow):



    def __init__(self):

        super().__init__()

        

        # Initialize database
        init_db()
        load_saved_lang()

        self.current_theme = AppTheme.SYSTEM

        self.current_filepath = ""



        self.setWindowTitle("Elite Chess Tournament Manager")
        self.setWindowIcon(QIcon(resource_path("resources/logo.png")))
        self.setMinimumSize(780, 560)
        self.resize(1240, 780)
        self._sidebar_mode = QSettings("EliteChess", "Settings").value("nav_mode", "sidebar") != "tabs"
        self._sidebar_user_collapsed = False
        self._sidebar_compact = False



        self.server_thread = None
        self.cf_process = None  # Cloudflare Tunnel process
        self._updating_restart = False
        self._pending_update_info = None
        self._bg_update_thread = None



        self._create_menu()

        self._create_toolbar()

        self._create_tabs()

        self._create_statusbar()

        self._apply_theme(self.current_theme)
        self._refresh_language_ui()

        

        self.tournament = Tournament() # Fallback

        QTimer.singleShot(0, self._show_dashboard)
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(3500, self._check_updates_silent)



    # ─── MENU ────────────────────────────────────────────────────────────



    def _create_menu(self):

        menubar = self.menuBar()



        # File
        self.file_menu = menubar.addMenu(tr("menu_file"))
        file_menu = self.file_menu

        self.dash_act = QAction(tr("act_dashboard"), self)
        dash_act = self.dash_act
        dash_act.triggered.connect(self._show_dashboard)
        file_menu.addAction(dash_act)

        file_menu.addSeparator()

        self.new_act = QAction(tr("act_new"), self)
        new_act = self.new_act
        new_act.setShortcut(QKeySequence.StandardKey.New)
        new_act.triggered.connect(self._new_tournament)
        file_menu.addAction(new_act)

        self.open_act = QAction(tr("act_open"), self)
        open_act = self.open_act
        open_act.setShortcut(QKeySequence.StandardKey.Open)
        open_act.triggered.connect(self._open_tournament)
        file_menu.addAction(open_act)

        self.save_act = QAction(tr("act_save"), self)
        save_act = self.save_act
        save_act.setShortcut(QKeySequence.StandardKey.Save)
        save_act.triggered.connect(self._save_tournament)
        file_menu.addAction(save_act)

        self.save_as_act = QAction(tr("act_save_as"), self)
        save_as_act = self.save_as_act
        save_as_act.setShortcut(QKeySequence.StandardKey.SaveAs)
        save_as_act.triggered.connect(self._save_tournament_as)

        file_menu.addAction(save_as_act)



        file_menu.addSeparator()



        html_act = QAction("HTML Dışa Aktar...", self)

        html_act.triggered.connect(self._export_html)

        file_menu.addAction(html_act)



        excel_act = QAction("Excel Dışa Aktar...", self)
        excel_act.triggered.connect(self._export_excel)
        file_menu.addAction(excel_act)

        trf_act = QAction("FIDE Turnuva Raporu (.trf)...", self)
        trf_act.triggered.connect(self._export_trf)
        file_menu.addAction(trf_act)

        self.pdf_menu = file_menu.addMenu(tr("menu_pdf"))
        pdf_menu = self.pdf_menu
        self.pdf_standings_act = QAction(tr("act_pdf_standings"), self)
        self.pdf_standings_act.triggered.connect(lambda: self._export_pdf("standings"))
        pdf_menu.addAction(self.pdf_standings_act)

        self.pdf_pairings_act = QAction(tr("act_pdf_pairings"), self)
        self.pdf_pairings_act.triggered.connect(lambda: self._export_pdf("pairings"))
        pdf_menu.addAction(self.pdf_pairings_act)

        self.pdf_start_act = QAction(tr("act_pdf_start"), self)
        self.pdf_start_act.triggered.connect(lambda: self._export_pdf("starting_rank"))
        pdf_menu.addAction(self.pdf_start_act)

        self.pdf_slips_act = QAction(tr("act_pdf_slips"), self)
        self.pdf_slips_act.triggered.connect(lambda: self._export_pdf("result_slips"))
        pdf_menu.addAction(self.pdf_slips_act)

        self.pdf_cats_act = QAction(tr("act_pdf_cats"), self)
        self.pdf_cats_act.triggered.connect(lambda: self._export_pdf("categories"))
        pdf_menu.addAction(self.pdf_cats_act)

        self.cat_dlg_act = QAction(tr("act_categories"), self)
        self.cat_dlg_act.triggered.connect(self._open_category_prizes)
        file_menu.addAction(self.cat_dlg_act)



        file_menu.addSeparator()



        exit_act = QAction("Çıkış", self)

        exit_act.setShortcut(QKeySequence("Alt+F4"))

        exit_act.triggered.connect(self.close)

        file_menu.addAction(exit_act)



        # Edit
        self.edit_menu = menubar.addMenu(tr("menu_edit"))
        edit_menu = self.edit_menu



        settings_act = QAction("Turnuva Ayarları...", self)

        settings_act.triggered.connect(self._edit_tournament_settings)

        edit_menu.addAction(settings_act)



        edit_menu.addSeparator()



        add_player_act = QAction("Oyuncu Ekle...", self)

        add_player_act.setShortcut(QKeySequence("Ctrl+N"))

        add_player_act.triggered.connect(self._add_player)

        edit_menu.addAction(add_player_act)



        fide_act = QAction("FIDE Listesinden Ekle...", self)

        fide_act.triggered.connect(self._fide_import)

        edit_menu.addAction(fide_act)



        import_list_act = QAction("Listeden İçe Aktar...", self)

        import_list_act.setShortcut(QKeySequence("Ctrl+I"))

        import_list_act.triggered.connect(self._import_player_list)

        edit_menu.addAction(import_list_act)



        edit_menu.addSeparator()



        add_team_act = QAction("Takım Ekle...", self)

        add_team_act.triggered.connect(self._add_team)

        edit_menu.addAction(add_team_act)



        # Pairings
        self.pair_menu = menubar.addMenu(tr("menu_pair"))
        pair_menu = self.pair_menu

        self.auto_pair_act = QAction(tr("act_auto_pair"), self)
        auto_pair_act = self.auto_pair_act
        auto_pair_act.setShortcut(QKeySequence("F9"))
        auto_pair_act.triggered.connect(self._generate_pairings)
        pair_menu.addAction(auto_pair_act)

        self.delete_round_act = QAction(tr("act_delete_round"), self)
        delete_round_act = self.delete_round_act
        delete_round_act.triggered.connect(self._delete_current_round)
        pair_menu.addAction(delete_round_act)

        # Rounds
        self.round_menu = menubar.addMenu(tr("menu_rounds"))
        round_menu = self.round_menu

        self.complete_act = QAction(tr("act_complete_round"), self)
        complete_act = self.complete_act
        complete_act.setShortcut(QKeySequence("F10"))
        complete_act.triggered.connect(self._complete_round)
        round_menu.addAction(complete_act)

        # View
        self.view_menu = menubar.addMenu(tr("menu_view"))
        view_menu = self.view_menu

        self.theme_menu = view_menu.addMenu(tr("menu_theme"))
        theme_menu = self.theme_menu

        for theme in AppTheme:
            act = QAction(theme.display_name, self)
            act.triggered.connect(lambda checked, t=theme: self._apply_theme(t))
            theme_menu.addAction(act)

        self.lang_menu = view_menu.addMenu(tr("menu_language"))
        tr_act = QAction("Türkçe (TR)", self)
        tr_act.triggered.connect(lambda: self._switch_language("tr"))
        self.lang_menu.addAction(tr_act)
        en_act = QAction("English (EN)", self)
        en_act.triggered.connect(lambda: self._switch_language("en"))
        self.lang_menu.addAction(en_act)

        nav_menu = view_menu.addMenu("Navigasyon Düzeni")
        nav_side_act = QAction("Sol Kenar Çubuğu (Modern)", self)
        nav_side_act.triggered.connect(lambda: self._set_navigation_mode(True))
        nav_menu.addAction(nav_side_act)
        nav_top_act = QAction("Üst Sekmeler (Klasik)", self)
        nav_top_act.triggered.connect(lambda: self._set_navigation_mode(False))
        nav_menu.addAction(nav_top_act)

        # Help
        self.help_menu = menubar.addMenu(tr("menu_help"))
        help_menu = self.help_menu
        self.check_updates_act = QAction(tr("act_check_updates"), self)
        self.check_updates_act.triggered.connect(self._check_updates_interactive)
        help_menu.addAction(self.check_updates_act)
        help_menu.addSeparator()
        self.about_act = QAction(tr("act_about"), self)
        about_act = self.about_act
        about_act.triggered.connect(self._show_about)
        help_menu.addAction(about_act)



    # ─── TOOLBAR ─────────────────────────────────────────────────────────



    def _create_toolbar(self):
        # Replaced bulky legacy QToolBar with sleek contextual TopBar inside _create_tabs()
        pass

    # ─── SIDEBAR + RESPONSIVE SHELL + TABS ───────────────────────────────

    def _create_tabs(self):
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ── Left Collapsible Sidebar ──
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(216)
        sb_layout = QVBoxLayout(self.sidebar)
        sb_layout.setContentsMargins(10, 12, 10, 12)
        sb_layout.setSpacing(4)

        # Brand Row
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(2, 0, 0, 8)
        brand_row.setSpacing(8)

        self.sb_logo_lbl = QLabel()
        self.sb_logo_lbl.setFixedSize(28, 28)
        logo_pm = QPixmap(resource_path("resources/logo.png"))
        if not logo_pm.isNull():
            scaled = logo_pm.scaled(28, 28, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            rounded = QPixmap(28, 28)
            rounded.fill(Qt.GlobalColor.transparent)
            p = QPainter(rounded)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            clip = QPainterPath()
            clip.addRoundedRect(0, 0, 28, 28, 7, 7)
            p.setClipPath(clip)
            p.drawPixmap(0, 0, scaled)
            p.end()
            self.sb_logo_lbl.setPixmap(rounded)
        brand_row.addWidget(self.sb_logo_lbl)

        self.sb_brand_lbl = QLabel("Elite Chess")
        self.sb_brand_lbl.setStyleSheet("font-size: 15px; font-weight: 700; letter-spacing: -0.2px;")
        brand_row.addWidget(self.sb_brand_lbl, 1)

        self.btn_sb_toggle = QPushButton("≡")
        self.btn_sb_toggle.setProperty("iconbtn", True)
        self.btn_sb_toggle.setFixedSize(30, 30)
        self.btn_sb_toggle.setToolTip("Kenar Çubuğunu Daralt / Genişlet")
        self.btn_sb_toggle.clicked.connect(self._toggle_sidebar_compact)
        brand_row.addWidget(self.btn_sb_toggle)
        sb_layout.addLayout(brand_row)

        self.sb_tournament_lbl = QLabel("Yeni Turnuva")
        self.sb_tournament_lbl.setProperty("muted", True)
        self.sb_tournament_lbl.setContentsMargins(4, 0, 4, 10)
        self.sb_tournament_lbl.setWordWrap(False)
        sb_layout.addWidget(self.sb_tournament_lbl)

        # Navigation items (synced 1:1 with self.tab_widget indices 0..5)
        self.nav_buttons = []
        nav_specs = [
            (0, "Genel Bakış", "trophy.svg"),
            (1, "Oyuncular", "users.svg"),
            (2, "Turlar", "rounds.svg"),
            (3, "Sıralama", "standings.svg"),
            (4, "Çapraz Tablo", "crosstable.svg"),
            (5, "Canlı Yayın", "broadcast.svg"),
        ]
        for idx, label, svg in nav_specs:
            btn = QPushButton(f"  {label}")
            btn.setProperty("nav", True)
            btn.setProperty("active", idx == 0)
            btn.setIcon(get_app_icon([], local_svg=svg))
            btn.setIconSize(QSize(17, 17))
            btn.setToolTip(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, i=idx: self.tab_widget.setCurrentIndex(i))
            sb_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        sb_layout.addStretch(1)

        # Sidebar Footer Quick Controls
        self.sb_footer_dash = QPushButton("  Ana Ekran")
        self.sb_footer_dash.setProperty("nav", True)
        self.sb_footer_dash.setIcon(get_app_icon([], local_svg="document-open.svg"))
        self.sb_footer_dash.setIconSize(QSize(15, 15))
        self.sb_footer_dash.clicked.connect(self._show_dashboard)
        sb_layout.addWidget(self.sb_footer_dash)

        self.sb_footer_settings = QPushButton("  Ayarlar")
        self.sb_footer_settings.setProperty("nav", True)
        self.sb_footer_settings.setIcon(get_app_icon([], local_svg="preferences-system.svg"))
        self.sb_footer_settings.setIconSize(QSize(15, 15))
        self.sb_footer_settings.clicked.connect(self._edit_tournament_settings)
        sb_layout.addWidget(self.sb_footer_settings)

        sb_util_row = QHBoxLayout()
        sb_util_row.setSpacing(6)
        self.sb_btn_theme = QPushButton("Tema")
        self.sb_btn_theme.setProperty("ghost", True)
        self.sb_btn_theme.setToolTip("Temayı Değiştir (Açık / Koyu / Modern Koyu)")
        self.sb_btn_theme.clicked.connect(self._cycle_theme)
        sb_util_row.addWidget(self.sb_btn_theme)

        self.sb_btn_lang = QPushButton("TR/EN")
        self.sb_btn_lang.setProperty("ghost", True)
        self.sb_btn_lang.setToolTip("Dil Değiştir")
        self.sb_btn_lang.clicked.connect(self._toggle_language)
        sb_util_row.addWidget(self.sb_btn_lang)
        sb_layout.addLayout(sb_util_row)

        root_layout.addWidget(self.sidebar)

        # ── Right Content Column (Slim TopBar + Stacked/Tab Pages) ──
        right_col = QWidget()
        right_layout = QVBoxLayout(right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.top_bar = QFrame()
        self.top_bar.setObjectName("TopBar")
        tb_layout = QHBoxLayout(self.top_bar)
        tb_layout.setContentsMargins(16, 10, 16, 10)
        tb_layout.setSpacing(8)

        self.topbar_title = QLabel("Genel Bakış")
        self.topbar_title.setStyleSheet("font-size: 16px; font-weight: 600;")
        tb_layout.addWidget(self.topbar_title)

        self.tb_btn_update = QPushButton("Güncelleme")
        self.tb_btn_update.setProperty("secondary", True)
        self.tb_btn_update.setToolTip("GitHub'da yeni güncelleme mevcut — kurmak için tıklayın")
        self.tb_btn_update.setVisible(False)
        self.tb_btn_update.clicked.connect(lambda: self._check_updates_interactive(use_cached=True))
        tb_layout.addWidget(self.tb_btn_update)

        tb_layout.addStretch(1)

        # Ghost secondary actions (clean hierarchy — zero visual noise)
        self.tb_btn_new = QPushButton("Yeni")
        self.tb_btn_new.setProperty("ghost", True)
        self.tb_btn_new.clicked.connect(self._new_tournament)
        tb_layout.addWidget(self.tb_btn_new)

        self.tb_btn_open = QPushButton("Aç")
        self.tb_btn_open.setProperty("ghost", True)
        self.tb_btn_open.clicked.connect(self._open_tournament)
        tb_layout.addWidget(self.tb_btn_open)

        self.tb_btn_save = QPushButton("Kaydet")
        self.tb_btn_save.setProperty("ghost", True)
        self.tb_btn_save.clicked.connect(self._save_tournament)
        tb_layout.addWidget(self.tb_btn_save)

        self.tb_btn_save_as = QPushButton("Farklı Kaydet")
        self.tb_btn_save_as.setProperty("ghost", True)
        self.tb_btn_save_as.clicked.connect(self._save_tournament_as)
        tb_layout.addWidget(self.tb_btn_save_as)

        self.tb_btn_add_p = QPushButton("+ Oyuncu")
        self.tb_btn_add_p.setProperty("ghost", True)
        self.tb_btn_add_p.clicked.connect(self._add_player)
        tb_layout.addWidget(self.tb_btn_add_p)

        self.tb_btn_import = QPushButton("İçe Aktar")
        self.tb_btn_import.setProperty("ghost", True)
        self.tb_btn_import.clicked.connect(self._import_player_list)
        tb_layout.addWidget(self.tb_btn_import)

        self.tb_btn_complete = QPushButton("Turu Tamamla")
        self.tb_btn_complete.setProperty("secondary", True)
        self.tb_btn_complete.clicked.connect(self._complete_round)
        tb_layout.addWidget(self.tb_btn_complete)

        # Single Primary CTA in the TopBar
        self.tb_btn_pair = QPushButton("Eşleştir")
        self.tb_btn_pair.clicked.connect(self._generate_pairings)
        tb_layout.addWidget(self.tb_btn_pair)

        right_layout.addWidget(self.top_bar)

        # Inner TabWidget (tabBar hidden in Sidebar mode, shown in Classic Top Tabs mode)
        content_wrap = QWidget()
        content_wrap_layout = QVBoxLayout(content_wrap)
        content_wrap_layout.setContentsMargins(14, 12, 14, 10)
        content_wrap_layout.setSpacing(0)

        self.tab_widget = QTabWidget()
        self.tab_widget.setIconSize(QSize(16, 16))
        self.tab_widget.currentChanged.connect(self._on_page_changed)
        content_wrap_layout.addWidget(self.tab_widget)
        right_layout.addWidget(content_wrap, 1)

        root_layout.addWidget(right_col, 1)
        self.setCentralWidget(root)

        self._create_tournament_tab()
        self._create_players_tab()
        self._create_rounds_tab()
        self._create_standings_tab()
        self._create_crosstable_tab()
        self._create_broadcast_tab()

        self._set_navigation_mode(self._sidebar_mode, save=False)

    def _set_navigation_mode(self, use_sidebar: bool, save: bool = True):
        self._sidebar_mode = use_sidebar
        if hasattr(self, "sidebar"):
            self.sidebar.setVisible(use_sidebar)
        if hasattr(self, "tab_widget"):
            self.tab_widget.tabBar().setVisible(not use_sidebar)
        if save:
            QSettings("EliteChess", "Settings").setValue("nav_mode", "sidebar" if use_sidebar else "tabs")

    def _toggle_sidebar_compact(self):
        self._sidebar_user_collapsed = not self._sidebar_user_collapsed
        self._apply_sidebar_width()

    def _apply_sidebar_width(self):
        if not hasattr(self, "sidebar"):
            return
        compact = self._sidebar_user_collapsed or (self.width() < 960)
        self._sidebar_compact = compact
        self.sidebar.setFixedWidth(62 if compact else 216)
        self.sb_logo_lbl.setVisible(not compact)
        self.sb_brand_lbl.setVisible(not compact)
        self.sb_tournament_lbl.setVisible(not compact)
        self.sb_btn_theme.setVisible(not compact)
        self.sb_btn_lang.setVisible(not compact)
        self._update_sidebar_labels()

        # Compact TopBar buttons on narrow windows so nothing ever clips
        narrow = self.width() < 980
        for b in (self.tb_btn_new, self.tb_btn_open, self.tb_btn_save_as, self.tb_btn_import):
            b.setVisible(not narrow)

    def _update_sidebar_labels(self):
        if not hasattr(self, "nav_buttons"):
            return
        t = getattr(self, "tournament", None)
        p_cnt = len(t.get_active_players()) if t else 0
        r_txt = f"{t.current_round}/{t.num_rounds}" if t else "0/0"
        live_on = bool(getattr(self, "server_thread", None))

        full_labels = [
            f"  {tr('tab_tournament')}",
            f"  {tr('tab_players')}  ({p_cnt})",
            f"  {tr('tab_rounds')}  ({r_txt})",
            f"  {tr('tab_standings')}",
            f"  {tr('tab_crosstable')}",
            f"  {tr('tab_broadcast')}" + ("  ●" if live_on else ""),
        ]
        for idx, btn in enumerate(self.nav_buttons):
            btn.setText("" if self._sidebar_compact else full_labels[idx])
        self.sb_footer_dash.setText("" if self._sidebar_compact else "  Ana Ekran")
        self.sb_footer_settings.setText("" if self._sidebar_compact else "  Ayarlar")

    def _on_page_changed(self, index: int):
        if hasattr(self, "nav_buttons"):
            for i, btn in enumerate(self.nav_buttons):
                btn.setProperty("active", i == index)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
        if hasattr(self, "topbar_title") and hasattr(self, "tab_widget"):
            self.topbar_title.setText(self.tab_widget.tabText(index))

    def _cycle_theme(self):
        order = [AppTheme.DARK, AppTheme.LIGHT, AppTheme.MODERN_DARK]
        try:
            nxt = order[(order.index(self.current_theme) + 1) % len(order)]
        except ValueError:
            nxt = AppTheme.LIGHT
        self._apply_theme(nxt)

    def _toggle_language(self):
        from i18n import get_lang
        self._switch_language("en" if get_lang() == "tr" else "tr")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_sidebar_width()

    def _create_tournament_tab(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(2, 2, 6, 12)
        layout.setSpacing(14)

        # ── 1. Hero Header Card ──
        hero = QFrame()
        hero.setProperty("card", True)
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(20, 18, 20, 18)
        hero_layout.setSpacing(16)

        hero_left = QVBoxLayout()
        hero_left.setSpacing(6)
        self.info_name = QLabel("Yeni Turnuva")
        self.info_name.setStyleSheet("font-size: 21px; font-weight: 700; letter-spacing: -0.3px;")
        self.info_name.setWordWrap(True)
        hero_left.addWidget(self.info_name)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(10)
        self.info_date = QLabel("—")
        self.info_date.setProperty("pill", True)
        self.info_location = QLabel("—")
        self.info_location.setProperty("pill", True)
        self.info_arbiter = QLabel("—")
        self.info_arbiter.setProperty("pill", True)
        meta_row.addWidget(self.info_date)
        meta_row.addWidget(self.info_location)
        meta_row.addWidget(self.info_arbiter)
        meta_row.addStretch(1)
        hero_left.addLayout(meta_row)
        hero_layout.addLayout(hero_left, 1)

        hero_btns = QHBoxLayout()
        hero_btns.setSpacing(8)
        btn_edit_settings = QPushButton("Ayarlar")
        btn_edit_settings.setProperty("secondary", True)
        btn_edit_settings.clicked.connect(self._edit_tournament_settings)
        hero_btns.addWidget(btn_edit_settings)

        btn_hero_pair = QPushButton("Turu Eşleştir")
        btn_hero_pair.clicked.connect(self._generate_pairings)
        hero_btns.addWidget(btn_hero_pair)
        hero_layout.addLayout(hero_btns)
        layout.addWidget(hero)

        # ── 2. 4-Column KPI Stat Cards ──
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(12)

        def make_kpi_card(title_txt: str):
            card = QFrame()
            card.setProperty("kpi", True)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(4)
            lbl_t = QLabel(title_txt)
            lbl_t.setProperty("muted", True)
            lbl_v = QLabel("—")
            lbl_v.setStyleSheet("font-size: 22px; font-weight: 700;")
            lbl_s = QLabel("")
            lbl_s.setProperty("muted", True)
            cl.addWidget(lbl_t)
            cl.addWidget(lbl_v)
            cl.addWidget(lbl_s)
            return card, lbl_v, lbl_s, cl

        kpi_p, self.info_players, self.kpi_players_sub, _ = make_kpi_card("SPORCULAR")
        kpi_r, self.info_rounds, self.kpi_rounds_sub, kpi_r_lay = make_kpi_card("TUR İLERLEMESİ")
        self.kpi_progress = QProgressBar()
        self.kpi_progress.setTextVisible(False)
        self.kpi_progress.setRange(0, 100)
        self.kpi_progress.setValue(0)
        kpi_r_lay.addWidget(self.kpi_progress)

        kpi_t, self.info_type, self.kpi_type_sub, _ = make_kpi_card("TURNUVA SİSTEMİ")
        self.info_type.setStyleSheet("font-size: 16px; font-weight: 700;")
        kpi_b, self.kpi_broadcast_val, self.kpi_broadcast_sub, _ = make_kpi_card("CANLI YAYIN")
        self.kpi_broadcast_val.setStyleSheet("font-size: 16px; font-weight: 700;")

        kpi_grid.addWidget(kpi_p, 0, 0)
        kpi_grid.addWidget(kpi_r, 0, 1)
        kpi_grid.addWidget(kpi_t, 0, 2)
        kpi_grid.addWidget(kpi_b, 0, 3)
        for c in range(4):
            kpi_grid.setColumnStretch(c, 1)
        layout.addLayout(kpi_grid)

        # ── 3. Lower 2-Column Workspace Cards ──
        lower_grid = QGridLayout()
        lower_grid.setSpacing(12)

        # Left: Quick Actions Card
        qa_card = QFrame()
        qa_card.setProperty("card", True)
        qa_layout = QVBoxLayout(qa_card)
        qa_layout.setContentsMargins(18, 16, 18, 16)
        qa_layout.setSpacing(10)
        qa_hdr = QLabel("Hızlı İşlemler")
        qa_hdr.setStyleSheet("font-size: 14px; font-weight: 600;")
        qa_layout.addWidget(qa_hdr)

        qa_btns = QGridLayout()
        qa_btns.setSpacing(8)
        actions = [
            ("+ Oyuncu Ekle", self._add_player, 0, 0),
            ("Liste İçe Aktar (.xlsx/.csv/.nat)", self._import_player_list, 0, 1),
            ("PDF Raporu (Sıralama)", lambda: self._export_pdf("standings"), 1, 0),
            ("Kategori & Ödüller", self._open_category_prizes, 1, 1),
            ("Canlı Yayın & QR Kod", lambda: self.tab_widget.setCurrentIndex(5), 2, 0),
            ("FIDE TRF16 Dışa Aktar", self._export_trf, 2, 1),
        ]
        for txt, fn, r_i, c_i in actions:
            b = QPushButton(txt)
            b.setProperty("ghost", True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            qa_btns.addWidget(b, r_i, c_i)
        qa_layout.addLayout(qa_btns)
        qa_layout.addStretch(1)

        # Right: Tiebreaks & Top 3 Leaders Card
        tb_card = QFrame()
        tb_card.setProperty("card", True)
        tb_layout = QVBoxLayout(tb_card)
        tb_layout.setContentsMargins(18, 16, 18, 16)
        tb_layout.setSpacing(10)

        tb_hdr = QLabel("Eşitlik Bozma Sıralaması (FIDE C.07)")
        tb_hdr.setStyleSheet("font-size: 14px; font-weight: 600;")
        tb_layout.addWidget(tb_hdr)

        self.info_tiebreaks = QLabel("—")
        self.info_tiebreaks.setWordWrap(True)
        self.info_tiebreaks.setProperty("muted", True)
        tb_layout.addWidget(self.info_tiebreaks)

        leaders_hdr = QLabel("Güncel İlk 3 Lider")
        leaders_hdr.setStyleSheet("font-size: 14px; font-weight: 600; margin-top: 8px;")
        tb_layout.addWidget(leaders_hdr)

        self.overview_leaders_lbl = QLabel("Turlar tamamlandığında liderler burada görünecektir.")
        self.overview_leaders_lbl.setProperty("muted", True)
        self.overview_leaders_lbl.setWordWrap(True)
        tb_layout.addWidget(self.overview_leaders_lbl)
        tb_layout.addStretch(1)

        lower_grid.addWidget(qa_card, 0, 0)
        lower_grid.addWidget(tb_card, 0, 1)
        lower_grid.setColumnStretch(0, 1)
        lower_grid.setColumnStretch(1, 1)
        layout.addLayout(lower_grid)
        layout.addStretch(1)

        scroll.setWidget(widget)
        self.tab_widget.addTab(scroll, get_app_icon(["trophy"], local_svg="trophy.svg"), "Turnuva")



    def _create_players_tab(self):

        widget = QWidget()

        layout = QVBoxLayout(widget)



        # Search

        search_layout = QHBoxLayout()

        self.player_search = QLineEdit()

        self.player_search.setPlaceholderText("🔍 Oyuncu ara...")

        self.player_search.textChanged.connect(self._filter_players)

        search_layout.addWidget(self.player_search)

        layout.addLayout(search_layout)



        # Player table

        self.player_table = QTableWidget()

        self.player_table.setAlternatingRowColors(True)

        self.player_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)

        self.player_table.verticalHeader().setVisible(False)

        self.player_table.setColumnCount(12)

        self.player_table.setHorizontalHeaderLabels(

            ["Kayıt", "No", "Ünvan", "Soyad", "Ad", "UKD", "ELO", "Rating", "Kulüp", "FIDE ID", "Takım", "Oynamadığı Turlar"]

        )

        self.player_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        self.player_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)

        self.player_table.horizontalHeader().setSectionResizeMode(11, QHeaderView.ResizeMode.Stretch)

        self.player_table.doubleClicked.connect(self._edit_player)

        self.player_table.itemChanged.connect(self._on_player_item_changed)

        

        # Context menu setup

        self.player_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        self.player_table.customContextMenuRequested.connect(self._show_player_context_menu)

        

        layout.addWidget(self.player_table)



        # Buttons

        btn_layout = QHBoxLayout()



        btn_select_all = QPushButton("Kayıt: Hepsini Seç")
        btn_select_all.setProperty("secondary", True)
        btn_select_all.clicked.connect(self._select_all_players)
        btn_layout.addWidget(btn_select_all)

        btn_deselect_all = QPushButton("Temizle")
        btn_deselect_all.setProperty("secondary", True)
        btn_deselect_all.clicked.connect(self._deselect_all_players)
        btn_layout.addWidget(btn_deselect_all)

        btn_start_rank = QPushButton("Başlangıç Sıralaması")
        btn_start_rank.setProperty("secondary", True)
        btn_start_rank.clicked.connect(self._generate_starting_rank)
        btn_layout.addWidget(btn_start_rank)

        btn_add = QPushButton("+ Ekle")
        btn_add.clicked.connect(self._add_player)
        btn_layout.addWidget(btn_add)

        btn_edit = QPushButton("Düzenle")
        btn_edit.setProperty("secondary", True)
        btn_edit.clicked.connect(self._edit_player)
        btn_layout.addWidget(btn_edit)

        btn_del = QPushButton("Sil")
        btn_del.setProperty("danger", True)
        btn_del.clicked.connect(self._delete_player)
        btn_layout.addWidget(btn_del)

        btn_fide = QPushButton("FIDE Import")
        btn_fide.setProperty("secondary", True)
        btn_fide.clicked.connect(self._fide_import)
        btn_layout.addWidget(btn_fide)

        btn_team = QPushButton("Takım Ekle")
        btn_team.setProperty("secondary", True)
        btn_team.clicked.connect(self._add_team)
        btn_layout.addWidget(btn_team)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.tab_widget.addTab(widget, get_app_icon(["users", "system-users"], local_svg="users.svg"), "Oyuncular")



    def _create_rounds_tab(self):

        widget = QWidget()

        layout = QVBoxLayout(widget)



        # Round selector

        round_layout = QHBoxLayout()

        round_layout.addWidget(QLabel("Tur:"))

        self.round_combo = QComboBox()

        self.round_combo.currentIndexChanged.connect(self._load_round)

        round_layout.addWidget(self.round_combo, 1)

        layout.addLayout(round_layout)



        # Pairing table
        self.pairing_table = PairingTable()
        self.pairing_table.result_changed.connect(self._on_result_changed)
        self.pairing_table.cellDoubleClicked.connect(self._on_pairing_double_click)
        layout.addWidget(self.pairing_table)

        # Quick keyboard entry legend
        shortcut_lbl = QLabel(
            "Hızlı Sonuç Girişi:  [1] 1-0  •  [2] ½-½  •  [3] 0-1  •  [4] 1-0(f)  •  [5] 0-1(f)  •  "
            "[6] 0-0(f)  •  [0/Del] Temizle  •  [↑/↓] Satır Seç  •  [Tab] Sonraki Boş Masa  •  [Home] 1. Masa  •  [Backspace] Geri"
        )
        shortcut_lbl.setWordWrap(True)
        shortcut_lbl.setStyleSheet("font-size: 11px; color: #94a3b8; padding: 2px 4px;")
        layout.addWidget(shortcut_lbl)



        # Buttons

        btn_layout = QHBoxLayout()



        btn_pair = QPushButton("Eşleştir")
        btn_pair.clicked.connect(self._generate_pairings)
        btn_layout.addWidget(btn_pair)

        btn_complete = QPushButton("Turu Tamamla")
        btn_complete.setProperty("secondary", True)
        btn_complete.clicked.connect(self._complete_round)
        btn_layout.addWidget(btn_complete)

        btn_manual = QPushButton("Manuel Düzenle")
        btn_manual.setProperty("secondary", True)
        btn_manual.setToolTip("Mevcut turda renk takası veya masa değişimi yapın (FIDE C1 kontrollü).")
        btn_manual.clicked.connect(self._open_manual_pairing_editor)
        btn_layout.addWidget(btn_manual)

        btn_slips = QPushButton("Sonuç Fişleri (PDF)")
        btn_slips.setProperty("secondary", True)
        btn_slips.setToolTip("Aktif tur için yazdırılabilir A4 masa sonuç fişleri oluşturur.")
        btn_slips.clicked.connect(lambda: self._export_pdf("result_slips"))
        btn_layout.addWidget(btn_slips)

        btn_delete = QPushButton("Turu Sil")
        btn_delete.setProperty("danger", True)
        btn_delete.clicked.connect(self._delete_current_round)
        btn_layout.addWidget(btn_delete)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.tab_widget.addTab(widget, get_app_icon(["rounds", "media-playlist-shuffle"], local_svg="rounds.svg"), "Turlar")



    def _create_standings_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # Team Standings (shown automatically in Team Swiss / when teams exist)
        self.team_standings_group = QGroupBox(tr("team_standings_title"))
        team_layout = QVBoxLayout(self.team_standings_group)
        self.team_standings_table = QTableWidget()
        self.team_standings_table.setColumnCount(6)
        self.team_standings_table.setHorizontalHeaderLabels([
            tr("col_rank"), tr("col_team"), tr("col_mp"),
            tr("col_gp"), tr("col_tbh"), tr("col_members")
        ])
        self.team_standings_table.setAlternatingRowColors(True)
        self.team_standings_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.team_standings_table.verticalHeader().setVisible(False)
        self.team_standings_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.team_standings_table.setMaximumHeight(240)
        team_layout.addWidget(self.team_standings_table)
        self.team_standings_group.setVisible(False)
        layout.addWidget(self.team_standings_group)

        self.standings_table = StandingsTable()
        self.standings_table.cellDoubleClicked.connect(self._on_standings_double_click)
        layout.addWidget(self.standings_table)



        btn_layout = QHBoxLayout()



        self.btn_refresh_standings = QPushButton(" Yenile")
        self.btn_refresh_standings.setIcon(get_app_icon(["view-refresh"], local_svg="view-refresh.svg"))
        self.btn_refresh_standings.setIconSize(QSize(16, 16))
        self.btn_refresh_standings.setProperty("secondary", True)
        self.btn_refresh_standings.clicked.connect(self._refresh_standings)
        btn_layout.addWidget(self.btn_refresh_standings)

        self.btn_export_html = QPushButton(" HTML Export")
        self.btn_export_html.setIcon(get_app_icon(["text-html"], local_svg="text-html.svg"))
        self.btn_export_html.setIconSize(QSize(16, 16))
        self.btn_export_html.setProperty("secondary", True)
        self.btn_export_html.clicked.connect(self._export_html)
        btn_layout.addWidget(self.btn_export_html)

        self.btn_export_excel = QPushButton(" Excel Export")
        self.btn_export_excel.setIcon(get_app_icon(["spreadsheet"], local_svg="spreadsheet.svg"))
        self.btn_export_excel.setIconSize(QSize(16, 16))
        self.btn_export_excel.setProperty("secondary", True)
        self.btn_export_excel.clicked.connect(self._export_excel)
        btn_layout.addWidget(self.btn_export_excel)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.tab_widget.addTab(widget, get_app_icon(["standings"], local_svg="standings.svg"), "Sıralama")

    def _create_crosstable_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self.crosstable_widget = CrossTableWidget()
        self.crosstable_widget.cellDoubleClicked.connect(self._on_crosstable_double_click)
        layout.addWidget(self.crosstable_widget)

        self.tab_widget.addTab(widget, get_app_icon(["crosstable", "spreadsheet"], local_svg="crosstable.svg"), "Çapraz Tablo")



    def _create_statusbar(self):

        self.status_bar = QStatusBar()

        self.setStatusBar(self.status_bar)

        self.status_label = QLabel()

        self.status_bar.addPermanentWidget(self.status_label)



    # ─── UI UPDATE ───────────────────────────────────────────────────────



    def _update_ui(self):

        t = self.tournament



        # Title

        title = f"{t.name} — Elite Chess Tournament Manager"

        if self.current_filepath:

            title = f"{t.name} [{os.path.basename(self.current_filepath)}] — Elite Chess Tournament Manager"

        self.setWindowTitle(title)



        # Tournament Dashboard Overview
        self.info_name.setText(t.name or "Yeni Turnuva")
        if hasattr(self, "sb_tournament_lbl"):
            self.sb_tournament_lbl.setText(t.name or "Yeni Turnuva")

        type_names = {
            TournamentType.SWISS: "İsviçre Sistemi",
            TournamentType.ROUND_ROBIN: "Round-Robin (Berger)",
            TournamentType.TEAM_SWISS: "Takım İsviçre",
        }
        self.info_type.setText(type_names.get(t.tournament_type, "—"))
        if hasattr(self, "kpi_type_sub"):
            extra = "Baku Acc." if getattr(t, "use_baku_acceleration", False) else "FIDE C.04.3 (2026)"
            self.kpi_type_sub.setText(extra)

        self.info_date.setText(f"Tarih: {t.date}" if t.date else "Tarih: —")
        self.info_location.setText(f"Konum: {t.location}" if t.location else "Konum: —")
        self.info_arbiter.setText(f"Hakem: {t.arbiter}" if t.arbiter else "Hakem: —")

        self.info_rounds.setText(f"{t.current_round} / {t.num_rounds}")
        if hasattr(self, "kpi_progress"):
            pct = int((t.current_round / t.num_rounds) * 100) if t.num_rounds > 0 else 0
            self.kpi_progress.setValue(pct)
            self.kpi_rounds_sub.setText(f"%{pct} tamamlandı")

        active_cnt = len(t.get_active_players())
        total_cnt = len(t.players)
        self.info_players.setText(str(active_cnt))
        if hasattr(self, "kpi_players_sub"):
            self.kpi_players_sub.setText(f"{total_cnt} kayıtlı toplam")

        if hasattr(self, "kpi_broadcast_val"):
            if self.server_thread:
                self.kpi_broadcast_val.setText("●  Yayında")
                self.kpi_broadcast_val.setStyleSheet("font-size: 16px; font-weight: 700; color: #22c55e;")
                self.kpi_broadcast_sub.setText(f"Port {getattr(self.server_thread, 'port', 8080)}")
            else:
                self.kpi_broadcast_val.setText("Kapalı")
                self.kpi_broadcast_val.setStyleSheet("font-size: 16px; font-weight: 700;")
                self.kpi_broadcast_sub.setText("Canlı Yayın sekmesinden açın")

        tb_text = "  •  ".join(f"{i+1}. {tb.value} ({tb.display_name})" for i, tb in enumerate(t.tiebreak_order))
        self.info_tiebreaks.setText(tb_text or "—")

        if hasattr(self, "overview_leaders_lbl"):
            if t.current_round > 0 and t.players:
                top3 = calculate_all_standings(t)[:3]
                lines = [f"<b>{i+1}.</b>  {s['player'].full_name} — <b>{s['score']:.1f} puan</b>" for i, s in enumerate(top3)]
                self.overview_leaders_lbl.setText("<br>".join(lines))
            else:
                self.overview_leaders_lbl.setText("Turlar tamamlandığında liderler burada görünecektir.")

        self._update_sidebar_labels()



        self._refresh_player_table()



        # Rounds tab

        self._update_round_combo()



        # Standings tab

        self._refresh_standings()

        

        # Auto-save

        if hasattr(self, 'tournament') and self.tournament:

            try:

                save_tournament_to_db(self.tournament)

            except Exception as e:

                print(f"Auto-save error: {e}")



        # Status bar

        self._update_tournament_info()



        # Sync Web Server & Live Broadcast Preview
        if self.server_thread:
            self.server_thread.update_tournament(self.tournament)
        self._refresh_broadcast_preview()



    def _update_tournament_info(self):

        t = self.tournament

        type_names = {

            TournamentType.SWISS: "İsviçre Sistemi",

            TournamentType.ROUND_ROBIN: "Round-Robin (Berger)",

            TournamentType.TEAM_SWISS: "Takım İsviçre",

        }

        self.status_label.setText(

            f"Oyuncular: {len(t.get_active_players())} | "

            f"Tur: {t.current_round}/{t.num_rounds} | "

            f"Sistem: {type_names.get(t.tournament_type, '—')}"

        )



    def _refresh_player_table(self):

        self.player_table.blockSignals(True)

        players = self.tournament.players

        self.player_table.setRowCount(len(players))

        

        # Calculate missed rounds

        missed_rounds_map = {p.id: [] for p in players}

        for rnd in self.tournament.rounds:

            paired_players = set()

            for m in rnd.matches:

                if m.white_id != "BYE": paired_players.add(m.white_id)

                if m.black_id != "BYE": paired_players.add(m.black_id)

            for p in players:

                if p.id not in paired_players:

                    missed_rounds_map[p.id].append(str(rnd.round_number))



        for row, p in enumerate(players):

            # Kayıt checkbox

            check_item = QTableWidgetItem()

            check_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

            check_item.setCheckState(Qt.CheckState.Checked if p.is_registered else Qt.CheckState.Unchecked)

            self.player_table.setItem(row, 0, check_item)

            

            # Non-editable cells

            no_item = QTableWidgetItem(str(row + 1))

            no_item.setFlags(no_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.player_table.setItem(row, 1, no_item)

            

            title_item = QTableWidgetItem(p.display_title)

            title_item.setFlags(title_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.player_table.setItem(row, 2, title_item)

            

            surname_item = QTableWidgetItem(p.surname)

            surname_item.setFlags(surname_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.player_table.setItem(row, 3, surname_item)

            

            name_item = QTableWidgetItem(p.name)

            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.player_table.setItem(row, 4, name_item)

            

            # Editable UKD/ELO

            ukd_item = QTableWidgetItem(str(p.ukd) if p.ukd > 0 else "")

            self.player_table.setItem(row, 5, ukd_item)

            

            elo_item = QTableWidgetItem(str(p.elo) if p.elo > 0 else "")

            self.player_table.setItem(row, 6, elo_item)

            

            # Non-editable Rating

            rating_item = QTableWidgetItem(str(p.rating) if p.rating > 0 else "—")

            rating_item.setFlags(rating_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.player_table.setItem(row, 7, rating_item)

            

            club_item = QTableWidgetItem(p.club)

            club_item.setFlags(club_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.player_table.setItem(row, 8, club_item)

            

            fide_item = QTableWidgetItem(p.fide_id)

            fide_item.setFlags(fide_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.player_table.setItem(row, 9, fide_item)



            team = self.tournament.get_team_by_id(p.team_id) if p.team_id else None

            team_item = QTableWidgetItem(team.name if team else "—")

            team_item.setFlags(team_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            self.player_table.setItem(row, 10, team_item)

            

            missed = missed_rounds_map.get(p.id, [])

            missed_item = QTableWidgetItem(", ".join(missed) if missed else "—")

            missed_item.setFlags(missed_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            missed_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.player_table.setItem(row, 11, missed_item)



            if not p.is_active:

                for col in range(12):

                    item = self.player_table.item(row, col)

                    if item:

                        item.setForeground(Qt.GlobalColor.gray)

                        if col == 0:

                            # Disable checkbox if inactive

                            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)

                            

        self.player_table.blockSignals(False)



    def _select_all_players(self):

        for p in self.tournament.players:

            if p.is_active:

                p.is_registered = True

        self._update_ui()

        

    def _deselect_all_players(self):

        for p in self.tournament.players:

            if p.is_active:

                p.is_registered = False

        self._update_ui()



    def _on_player_item_changed(self, item):

        row = item.row()

        col = item.column()

        if row < 0 or row >= len(self.tournament.players):

            return

            

        p = self.tournament.players[row]

        changed = False

        

        if col == 0:  # Kayıt Checkbox

            checked = item.checkState() == Qt.CheckState.Checked

            if p.is_registered != checked:

                p.is_registered = checked

                changed = True

        elif col == 5:  # UKD

            text = item.text().strip()

            try:

                new_ukd = int(text) if text else 0

                if p.ukd != new_ukd:

                    p.ukd = new_ukd

                    changed = True

            except ValueError:

                pass # Revert if invalid on next refresh

        elif col == 6:  # ELO

            text = item.text().strip()

            try:

                new_elo = int(text) if text else 0

                if p.elo != new_elo:

                    p.elo = new_elo

                    changed = True

            except ValueError:

                pass

                

        if changed:

            if col in (5, 6):

                p.update_rating()

            self._update_ui()



    def _filter_players(self, text: str):

        text = text.lower()

        for row in range(self.player_table.rowCount()):

            match = False

            for col in range(self.player_table.columnCount()):

                item = self.player_table.item(row, col)

                if item and text in item.text().lower():

                    match = True

                    break

            self.player_table.setRowHidden(row, not match)



    def _update_round_combo(self):

        self.round_combo.blockSignals(True)

        self.round_combo.clear()

        for rnd in self.tournament.rounds:

            status = "✅" if rnd.is_completed else "⏳"

            self.round_combo.addItem(f"{status} Tur {rnd.round_number}", rnd.round_number)

        self.round_combo.blockSignals(False)



        if self.tournament.rounds:

            self.round_combo.setCurrentIndex(len(self.tournament.rounds) - 1)

            self._load_round()



    def _load_round(self):

        idx = self.round_combo.currentIndex()

        if idx < 0 or idx >= len(self.tournament.rounds):

            return

        rnd = self.tournament.rounds[idx]

        self.pairing_table.load_round(self.tournament, rnd)



    def _refresh_standings(self):

        if not self.tournament.players:

            self.standings_table.setRowCount(0)

            if hasattr(self, 'crosstable_widget'):

                self.crosstable_widget.setRowCount(0)

                self.crosstable_widget.setColumnCount(0)

            return

        standings = calculate_all_standings(self.tournament)

        self.standings_table.update_standings(standings, self.tournament)

        # Update Team Standings view when in Team Swiss or teams exist
        if hasattr(self, "team_standings_group"):
            show_teams = (
                self.tournament.tournament_type == TournamentType.TEAM_SWISS
                or len(self.tournament.teams) > 0
            )
            self.team_standings_group.setVisible(show_teams)
            if show_teams:
                t_standings = calculate_team_standings(self.tournament)
                self.team_standings_table.setRowCount(len(t_standings))
                for row_i, ts in enumerate(t_standings):
                    tm = ts["team"]
                    vals = [
                        str(ts["rank"]),
                        tm.name,
                        f"{ts['match_points']:.1f}",
                        f"{ts['game_points']:.1f}",
                        f"{ts['team_buchholz']:.1f}",
                        str(len(tm.player_ids)),
                    ]
                    for col_i, val in enumerate(vals):
                        it = QTableWidgetItem(val)
                        if col_i != 1:
                            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                        self.team_standings_table.setItem(row_i, col_i, it)

        if hasattr(self, 'crosstable_widget'):

            self.crosstable_widget.update_table(standings, self.tournament)

    def _switch_language(self, lang: str):
        set_lang(lang)
        self._refresh_language_ui()
        self.status_bar.showMessage(tr("lang_changed_msg"), 4000)

    def _refresh_language_ui(self):
        """Instantly refresh menus, tabs, and headers to the active language (TR / EN)."""
        if hasattr(self, "file_menu"):
            self.file_menu.setTitle(tr("menu_file"))
            self.edit_menu.setTitle(tr("menu_edit"))
            self.pair_menu.setTitle(tr("menu_pair"))
            self.round_menu.setTitle(tr("menu_rounds"))
            self.view_menu.setTitle(tr("menu_view"))
            self.theme_menu.setTitle(tr("menu_theme"))
            self.lang_menu.setTitle(tr("menu_language"))
            self.help_menu.setTitle(tr("menu_help"))
            self.pdf_menu.setTitle(tr("menu_pdf"))
            self.dash_act.setText(tr("act_dashboard"))
            self.new_act.setText(tr("act_new"))
            self.open_act.setText(tr("act_open"))
            self.save_act.setText(tr("act_save"))
            self.save_as_act.setText(tr("act_save_as"))
            self.pdf_standings_act.setText(tr("act_pdf_standings"))
            self.pdf_pairings_act.setText(tr("act_pdf_pairings"))
            self.pdf_start_act.setText(tr("act_pdf_start"))
            self.pdf_slips_act.setText(tr("act_pdf_slips"))
            self.pdf_cats_act.setText(tr("act_pdf_cats"))
            self.cat_dlg_act.setText(tr("act_categories"))
            self.auto_pair_act.setText(tr("act_auto_pair"))
            self.delete_round_act.setText(tr("act_delete_round"))
            self.complete_act.setText(tr("act_complete_round"))
            if hasattr(self, "check_updates_act"):
                self.check_updates_act.setText(tr("act_check_updates"))
            self.about_act.setText(tr("act_about"))
        if hasattr(self, "tab_widget") and self.tab_widget.count() >= 6:
            tab_keys = [
                "tab_tournament", "tab_players", "tab_rounds",
                "tab_standings", "tab_crosstable", "tab_broadcast"
            ]
            for idx, key in enumerate(tab_keys):
                self.tab_widget.setTabText(idx, tr(key))
            self._update_sidebar_labels()
            if hasattr(self, "topbar_title"):
                self.topbar_title.setText(self.tab_widget.tabText(self.tab_widget.currentIndex()))
        if hasattr(self, "team_standings_group"):
            self.team_standings_group.setTitle(tr("team_standings_title"))
            self.team_standings_table.setHorizontalHeaderLabels([
                tr("col_rank"), tr("col_team"), tr("col_mp"),
                tr("col_gp"), tr("col_tbh"), tr("col_members")
            ])



    # ─── ACTIONS ─────────────────────────────────────────────────────────



    def _show_about(self):
        short_sha = get_short_commit()
        QMessageBox.about(self, "Elite Chess Hakkında",
            "<h3>Elite Chess Tournament Manager</h3>"
            f"<p>Version {APP_VERSION} ({short_sha})</p>"
            "<p>Profesyonel satranç turnuva yönetimi ve canlı yayın sistemi.</p>"
            "<hr>"
            "<p><b>Designed & Developed by Emir Cica</b></p>")

    def _check_updates_silent(self):
        """Non-intrusive startup check against GitHub main commits & releases."""
        if self._bg_update_thread is not None and self._bg_update_thread.isRunning():
            return
        self._bg_update_thread = UpdateCheckThread()
        self._bg_update_thread.result_ready.connect(self._on_silent_update_checked)
        self._bg_update_thread.start()

    def _on_silent_update_checked(self, info: UpdateInfo):
        if info and info.has_update:
            self._pending_update_info = info
            short_remote = get_short_commit(info.remote_commit or info.remote_main_commit)
            if hasattr(self, "tb_btn_update"):
                self.tb_btn_update.setText(f"Güncelle ({short_remote})")
                self.tb_btn_update.setVisible(True)
            if hasattr(self, "status_bar"):
                self.status_bar.showMessage(
                    f"Yeni güncelleme mevcut: {info.remote_version or 'main'} ({short_remote}) — Yardım → Güncellemeleri Kontrol Et",
                    8000,
                )

    def _check_updates_interactive(self, use_cached: bool = False):
        """Open the commit-aware GitHub auto-updater dialog."""
        cached = self._pending_update_info if use_cached else None
        dlg = UpdateDialog(self, preloaded_info=cached)
        dlg.exec()
        # Clear cached info if user ran a fresh check inside the dialog
        if dlg._info is not None:
            self._pending_update_info = dlg._info if dlg._info.has_update else None
            if hasattr(self, "tb_btn_update"):
                self.tb_btn_update.setVisible(bool(dlg._info.has_update))

    def _show_dashboard(self):
        dlg = DashboardDialog(self)
        if dlg.exec():
            if dlg.open_file_requested:
                self._open_tournament()
            elif dlg.selected_tournament_id:
                t = load_tournament_from_db(dlg.selected_tournament_id)
                if t:
                    self.tournament = t
                    self.current_filepath = ""
                    self._update_ui()
                else:
                    QMessageBox.critical(self, "Hata", "Turnuva veritabanından yüklenemedi!")
            else:
                self._new_tournament()



    def _new_tournament(self):

        if self.tournament.players:

            reply = QMessageBox.question(

                self, "Yeni Turnuva",

                "Mevcut turnuva kaydedilsin mi?",

                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No |

                QMessageBox.StandardButton.Cancel

            )

            if reply == QMessageBox.StandardButton.Yes:

                self._save_tournament()

            elif reply == QMessageBox.StandardButton.Cancel:

                return



        dlg = TournamentDialog(parent=self)

        if dlg.exec():

            self.tournament = dlg.get_tournament()

            self.current_filepath = ""

            self._update_ui()



    def _open_tournament(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Turnuva Aç", "",
            "Swiss Tournament Files (*.swt);;JSON Files (*.json);;Oyuncu Listeleri (*.nat *.csv *.xlsx *.tsv);;All Files (*)"
        )
        if filepath:
            lower = filepath.lower()
            if lower.endswith((".nat", ".csv", ".xlsx", ".tsv")):
                reply = QMessageBox.question(
                    self,
                    "Oyuncu Listesi Algılandı",
                    f"'{os.path.basename(filepath)}' bir turnuva dosyası değil, oyuncu listesi dosyasıdır.\n\n"
                    "Bu dosyadaki oyuncuları turnuvaya aktarmak ister misiniz?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                if reply == QMessageBox.StandardButton.Yes:
                    self._import_player_list(initial_filepath=filepath)
                return

            t = load_tournament(filepath)
            if t:
                self.tournament = t
                self.current_filepath = filepath
                self._update_ui()
            else:
                QMessageBox.critical(self, "Hata", "Dosya yüklenemedi!\nLütfen geçerli bir turnuva dosyası (*.swt) seçtiğinizden emin olun.")



    def _save_tournament(self):
        saved_db = False
        try:
            save_tournament_to_db(self.tournament)
            saved_db = True
        except Exception as e:
            QMessageBox.critical(self, "Hata", f"Veritabanına kaydetme başarısız:\n{e}")
            return

        if self.current_filepath:
            if save_tournament(self.tournament, self.current_filepath):
                self.status_bar.showMessage(f"Kaydedildi: {os.path.basename(self.current_filepath)}", 3000)
            else:
                QMessageBox.critical(self, "Hata", "Dosyaya kaydetme başarısız!")
        elif saved_db:
            self.status_bar.showMessage("Turnuva güncel haliyle kaydedildi!", 3000)



    def _save_tournament_as(self):
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Turnuva Kaydet", f"{self.tournament.name}.swt",
            "Swiss Tournament Files (*.swt);;JSON Files (*.json)"
        )
        if filepath:
            # Ask if it should be a new tournament in the dashboard
            reply = QMessageBox.question(
                self, "Kopya Oluşturulsun mu?",
                "Bu dosyayı yeni bir turnuva kaydı (kopya) olarak mı oluşturmak istiyorsunuz?\n\n"
                "Evet: Ana ekranda (Dashboard) ayrı bir kayıt olarak görünür.\n"
                "Hayır: Mevcut turnuva kaydını bu dosyaya bağlar.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel
            )
            
            if reply == QMessageBox.StandardButton.Cancel:
                return

            if reply == QMessageBox.StandardButton.Yes:
                # Generate new identity for the copy
                self.tournament.id = str(uuid.uuid4())
            
            self.current_filepath = filepath
            self._save_tournament()
            self._update_ui()



    def _export_html(self):

        filepath, _ = QFileDialog.getSaveFileName(

            self, "HTML Dışa Aktar", f"{self.tournament.name}.html",

            "HTML Files (*.html)"

        )

        if filepath:

            if export_html(self.tournament, filepath):

                QMessageBox.information(self, "Başarılı", "HTML dosyası oluşturuldu!")

            else:

                QMessageBox.critical(self, "Hata", "HTML export başarısız!")



    def _export_excel(self):

        filepath, _ = QFileDialog.getSaveFileName(

            self, "Excel Dışa Aktar", f"{self.tournament.name}.xlsx",

            "Excel Files (*.xlsx)"

        )

        if filepath:

            if export_excel(self.tournament, filepath):

                QMessageBox.information(self, "Başarılı", "Excel dosyası oluşturuldu!")

            else:
                QMessageBox.critical(self, "Hata", "Excel export başarısız!")

    def _export_trf(self):
        filepath, _ = QFileDialog.getSaveFileName(
            self, "FIDE TRF Dışa Aktar", f"{self.tournament.name}.trf",
            "FIDE Tournament Report (*.trf);;All Files (*)"
        )
        if filepath:
            if export_trf(self.tournament, filepath):
                QMessageBox.information(self, "Başarılı", "FIDE TRF dosyası başarıyla oluşturuldu!")
            else:
                QMessageBox.critical(self, "Hata", "TRF dosyası oluşturulamadı!")

    def _export_pdf(self, report_type: str):
        labels = {
            "standings": ("Sıralama PDF Kaydet", f"{self.tournament.name}_Siralama.pdf"),
            "pairings": ("Eşlendirme PDF Kaydet", f"{self.tournament.name}_Tur{self.tournament.current_round}.pdf"),
            "starting_rank": ("Başlangıç Listesi PDF Kaydet", f"{self.tournament.name}_Baslangic.pdf"),
            "result_slips": ("Sonuç Fişleri PDF Kaydet", f"{self.tournament.name}_Tur{self.tournament.current_round}_Fisler.pdf"),
            "categories": ("Kategori & Ödül PDF Kaydet", f"{self.tournament.name}_Oduller.pdf"),
        }
        title, default_name = labels.get(report_type, ("PDF Kaydet", f"{self.tournament.name}.pdf"))
        r_num = self.round_combo.currentData() if hasattr(self, "round_combo") and self.round_combo.currentData() else self.tournament.current_round
        if report_type in ("pairings", "result_slips") and not r_num:
            QMessageBox.warning(self, "Uyarı", "Henüz eşlendirilmiş bir tur bulunmuyor.")
            return
        filepath, _ = QFileDialog.getSaveFileName(self, title, default_name, "PDF Dosyası (*.pdf)")
        if filepath:
            if export_pdf_report(self.tournament, filepath, report_type=report_type, round_number=r_num):
                QMessageBox.information(self, "Başarılı", f"PDF raporu başarıyla oluşturuldu:\n{filepath}")
            else:
                QMessageBox.critical(self, "Hata", "PDF raporu oluşturulamadı!")

    def _open_manual_pairing_editor(self):
        if not self.tournament.rounds:
            QMessageBox.warning(self, "Uyarı", "Düzenlenecek bir tur bulunmuyor.")
            return
        r_num = self.round_combo.currentData() or self.tournament.current_round
        rnd = next((r for r in self.tournament.rounds if r.round_number == r_num), None)
        if not rnd:
            return
        if rnd.is_completed:
            QMessageBox.warning(self, "Uyarı", "Tamamlanmış bir turun eşlendirmeleri manuel düzenlenemez.")
            return
        dlg = ManualPairingDialog(self.tournament, rnd, self)
        if dlg.exec():
            rnd.matches = dlg.get_matches()
            self._load_round()
            if self.server_thread:
                self.server_thread.update_tournament(self.tournament)
            self.status_bar.showMessage(f"Tur {rnd.round_number} eşlendirmeleri manuel olarak güncellendi.", 4000)

    def _open_category_prizes(self):
        dlg = CategoryPrizesDialog(self.tournament, self)
        dlg.exec()



    def _edit_tournament_settings(self):

        dlg = TournamentDialog(self.tournament, self)

        if dlg.exec():

            self.tournament = dlg.get_tournament()

            self._update_ui()



    def _add_player(self):

        dlg = PlayerDialog(teams=self.tournament.teams, parent=self)

        if dlg.exec():

            player = dlg.get_player()

            self.tournament.players.append(player)

            if player.team_id:

                team = self.tournament.get_team_by_id(player.team_id)

                if team and player.id not in team.player_ids:

                    team.player_ids.append(player.id)

            self._update_ui()



    def _edit_player(self):

        row = self.player_table.currentRow()

        if row < 0 or row >= len(self.tournament.players):

            return

        player = self.tournament.players[row]

        dlg = PlayerDialog(player, self.tournament.teams, self)

        if dlg.exec():

            self._update_ui()



    def _delete_player(self):

        row = self.player_table.currentRow()

        if row < 0 or row >= len(self.tournament.players):

            return

        player = self.tournament.players[row]



        if self.tournament.current_round > 0:

            player.is_active = not player.is_active

            status = "deaktif" if not player.is_active else "aktif"

            self.status_bar.showMessage(f"{player.full_name} {status} edildi", 3000)

        else:

            reply = QMessageBox.question(

                self, "Oyuncu Sil",

                f"{player.full_name} silinsin mi?",

                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No

            )

            if reply == QMessageBox.StandardButton.Yes:

                self.tournament.players.remove(player)

        self._update_ui()



    def _add_team(self):

        dlg = TeamDialog(parent=self)

        if dlg.exec():

            team = dlg.get_team()

            self.tournament.teams.append(team)

            self.status_bar.showMessage(f"Takım eklendi: {team.name}", 3000)



    def _fide_import(self):

        dlg = FideSearchDialog(self)

        if dlg.exec():

            players = dlg.get_selected_players()

            for p in players:

                self.tournament.players.append(p)

            if players:

                self.status_bar.showMessage(f"{len(players)} oyuncu eklendi!", 3000)

                self._update_ui()



    def _import_player_list(self, initial_filepath: str = None):
        dlg = PlayerListImportDialog(self, initial_filepath=initial_filepath)

        if dlg.exec():

            players = dlg.get_players()

            for p in players:

                self.tournament.players.append(p)

            if players:

                self.status_bar.showMessage(f"{len(players)} oyuncu listeden içe aktarıldı!", 5000)

                self._update_ui()



    def _generate_starting_rank(self):

        """Sort players by FIDE rules: Rating -> Title -> Alphabetical."""

        if not self.tournament.players:

            return

            

        def get_title_value(title):

            # Sort order for titles: GM > IM > FM > CM > WGM > WIM > WFM > WCM > NM > NONE

            order = {

                Title.GM: 10, Title.IM: 9, Title.FM: 8, Title.CM: 7,

                Title.WGM: 6, Title.WIM: 5, Title.WFM: 4, Title.WCM: 3,

                Title.NM: 2, Title.NONE: 1

            }

            return order.get(title, 0)

            

        self.tournament.players.sort(
            key=lambda p: (
                -p.rating,
                -get_title_value(p.title),
                turkish_sort_key(p.surname),
                turkish_sort_key(p.name)
            )
        )

        self._update_ui()

        self.status_bar.showMessage("Başlangıç sıralaması oluşturuldu.", 3000)



    def _show_player_context_menu(self, position):

        row = self.player_table.rowAt(position.y())

        if row < 0 or row >= len(self.tournament.players):

            return

            

        player = self.tournament.players[row]

        menu = QMenu()

        

        # Withdraw action

        if player.is_active:

            withdraw_act = QAction("🚫 Turnuvadan Çek (Withdraw)", self)

            withdraw_act.triggered.connect(lambda: self._set_player_withdrawn(player, True))

            menu.addAction(withdraw_act)

        else:

            restore_act = QAction("✅ Turnuvaya Geri Al", self)

            restore_act.triggered.connect(lambda: self._set_player_withdrawn(player, False))

            menu.addAction(restore_act)

            

        menu.exec(self.player_table.viewport().mapToGlobal(position))

        

    def _set_player_withdrawn(self, player, withdrawn: bool):

        player.is_active = not withdrawn

        if withdrawn:

            player.withdrawn_after_round = self.tournament.current_round

        else:

            player.withdrawn_after_round = 0

        self._update_ui()

        status = "turnuvadan çekildi" if withdrawn else "turnuvaya geri alındı"

        self.status_bar.showMessage(f"{player.full_name} {status}.", 3000)



    def _generate_pairings(self):

        if not self.tournament.get_active_players():

            QMessageBox.warning(self, "Uyarıı", "Oyuncu eklenmemiş!")

            return



        if len(self.tournament.get_active_players()) < 2:

            QMessageBox.warning(self, "Uyarıı", "En az 2 oyuncu gerekli!")

            return



        # Check if current round is incomplete

        if self.tournament.rounds:

            last_round = self.tournament.rounds[-1]

            if not last_round.is_completed:

                QMessageBox.warning(self, "Uyarıı", "Mevcut tur henüz tamamlanmadı!")

                return



        if self.tournament.current_round >= self.tournament.num_rounds:

            QMessageBox.information(self, "Bilgi", "Tüm turlar tamamlandı!")

            return



        # Check for unpaired players and ask for confirmation

        unpaired_players = [p for p in self.tournament.players if not p.is_active or not p.is_registered]

        if unpaired_players:

            # Calculate missed rounds

            missed_rounds_map = {p.id: [] for p in self.tournament.players}

            for round_obj in self.tournament.rounds:

                paired_players = set()

                for m in round_obj.matches:

                    if m.white_id != "BYE": paired_players.add(m.white_id)

                    if m.black_id != "BYE": paired_players.add(m.black_id)

                for p in self.tournament.players:

                    if p.id not in paired_players:

                        missed_rounds_map[p.id].append(str(round_obj.round_number))

            

            dlg = UnpairedPlayersDialog(unpaired_players, missed_rounds_map, self)

            if not dlg.exec():

                return



        rnd = generate_pairings(self.tournament)

        if rnd:

            self.tournament.rounds.append(rnd)

            self._update_ui()

            self.tab_widget.setCurrentIndex(2)  # Switch to rounds tab

            self.status_bar.showMessage(f"Tur {rnd.round_number} eşleştirildi!", 3000)

        else:

            QMessageBox.warning(self, "Hata", "Eşleştirme oluşturulamadı!")



    def _complete_round(self):

        if not self.tournament.rounds:

            QMessageBox.warning(self, "Uyarıı", "Henüz eşleştirme yapılmamış!")

            return



        current_idx = self.round_combo.currentIndex()

        if current_idx < 0:

            return



        rnd = self.tournament.rounds[current_idx]

        if rnd.is_completed:

            QMessageBox.information(self, "Bilgi", "Bu tur zaten tamamlanmış!")

            return



        # Check all results

        for match in rnd.matches:

            if not match.result.is_decided and not match.is_bye:

                QMessageBox.warning(

                    self, "Uyarıı",

                    "Tüm maç sonuçları girilmeden tur tamamlanamaz!"

                )

                return



        rnd.is_completed = True

        self.tournament.current_round = rnd.round_number

        # FIDE/TSF rule: offer to withdraw players who lost by forfeit in this round
        self._prompt_withdraw_forfeit_losers(rnd)

        self._update_ui()

        self.status_bar.showMessage(f"Tur {rnd.round_number} tamamlandı!", 3000)

    def _find_forfeit_losers(self, rnd) -> list[tuple[int, Player]]:
        """Return list of (board_number, Player) for active players who lost by forfeit in `rnd`."""
        losers = []
        seen = set()
        for m in rnd.matches:
            if m.is_bye:
                continue
            loser_ids = []
            if m.result == MatchResult.WHITE_FORFEIT:
                loser_ids.append(m.white_id)
            elif m.result == MatchResult.BLACK_FORFEIT:
                loser_ids.append(m.black_id)
            elif m.result == MatchResult.DOUBLE_FORFEIT:
                loser_ids.extend([m.white_id, m.black_id])
            for pid in loser_ids:
                if pid in seen:
                    continue
                p = self.tournament.get_player_by_id(pid)
                if p and p.is_active:
                    seen.add(pid)
                    losers.append((m.board, p))
        return losers

    def _prompt_withdraw_forfeit_losers(self, rnd):
        """Per FIDE/TSF rules, prompt arbiter to withdraw players who lost by forfeit from future pairings."""
        losers = self._find_forfeit_losers(rnd)
        if not losers:
            return

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Tur {rnd.round_number} — Hükmen Mağlup Olanlar")
        dlg.setMinimumWidth(440)
        v = QVBoxLayout(dlg)
        v.setSpacing(10)

        info = QLabel(
            f"<b>Tur {rnd.round_number}</b> içinde hükmen mağlup olan aşağıdaki sporcular bulundu.<br>"
            "FIDE / TSF kuralları gereği sonraki tur eşlendirmelerinden çıkarılacak (pasif yapılacak) "
            "sporcuları seçin:"
        )
        info.setWordWrap(True)
        v.addWidget(info)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMaximumHeight(240)
        box = QWidget()
        box_l = QVBoxLayout(box)
        box_l.setSpacing(6)

        checks = []
        for board_num, p in losers:
            cb = QCheckBox(f"Masa {board_num}  —  {p.full_name}")
            cb.setChecked(True)
            box_l.addWidget(cb)
            checks.append((cb, p))
        box_l.addStretch()
        scroll.setWidget(box)
        v.addWidget(scroll)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_keep = QPushButton("Herkes Devam Etsin")
        btn_keep.setProperty("secondary", True)
        btn_keep.clicked.connect(dlg.reject)
        btn_row.addWidget(btn_keep)
        btn_row.addStretch()

        btn_apply = QPushButton("Seçilenleri Çıkar (Pasif Yap)")
        btn_apply.setDefault(True)
        btn_apply.clicked.connect(dlg.accept)
        btn_row.addWidget(btn_apply)
        v.addLayout(btn_row)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            removed = 0
            for cb, p in checks:
                if cb.isChecked():
                    p.is_active = False
                    p.withdrawn_after_round = rnd.round_number
                    removed += 1
            if removed > 0:
                self.status_bar.showMessage(
                    f"{removed} sporcu hükmen mağlubiyet nedeniyle sonraki turlardan çıkarıldı.", 5000
                )



    def _delete_current_round(self):

        if not self.tournament.rounds:

            return



        current_idx = self.round_combo.currentIndex()

        if current_idx < 0:

            return



        rnd = self.tournament.rounds[current_idx]



        reply = QMessageBox.question(

            self, "Turu Sil",

            f"Tur {rnd.round_number} silinsin mi?",

            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No

        )

        if reply == QMessageBox.StandardButton.Yes:

            self.tournament.rounds.pop(current_idx)

            if self.tournament.rounds:

                self.tournament.current_round = max(

                    r.round_number for r in self.tournament.rounds if r.is_completed

                ) if any(r.is_completed for r in self.tournament.rounds) else 0

            else:

                self.tournament.current_round = 0

            self._update_ui()



    def _on_result_changed(self):

        self._refresh_standings()



    def _get_player_by_name(self, name: str) -> Player:

        for p in self.tournament.players:

            if p.full_name == name:

                return p

        return None



    def _on_standings_double_click(self, row, col):

        if not self.tournament.players: return

        if col == 3: # İsim sütunu

            item = self.standings_table.item(row, col)

            if item:

                p = self._get_player_by_name(item.text())

                if p:

                    dlg = PlayerDetailsDialog(p, self.tournament, self)

                    dlg.exec()



    def _on_crosstable_double_click(self, row, col):

        if not self.tournament.players: return

        if col == 2: # İsim sütunu

            item = self.crosstable_widget.item(row, col)

            if item:

                p = self._get_player_by_name(item.text())

                if p:

                    dlg = PlayerDetailsDialog(p, self.tournament, self)

                    dlg.exec()



    def _on_pairing_double_click(self, row, col):

        if not self.tournament.players: return

        if col in (2, 6): # Beyaz veya Siyah isim sütunu

            item = self.pairing_table.item(row, col)

            if item and item.text() != "BYE":

                p = self._get_player_by_name(item.text())

                if p:

                    dlg = PlayerDetailsDialog(p, self.tournament, self)

                    dlg.exec()



    def _apply_theme(self, theme: AppTheme):
        global _ICON_TINT_COLOR
        self.current_theme = theme
        resolved = detect_system_theme() if theme == AppTheme.SYSTEM else theme.value
        _ICON_TINT_COLOR = "#18191c" if resolved == "light" else "#f3f4f6"

        stylesheet = get_stylesheet(theme)
        QApplication.instance().setStyleSheet(stylesheet)

        # Re-tint sidebar, tab, and button icons for crisp contrast in both Light and Dark themes
        nav_svgs = ["trophy.svg", "users.svg", "rounds.svg", "standings.svg", "crosstable.svg", "broadcast.svg"]
        if hasattr(self, "nav_buttons"):
            for i, btn in enumerate(self.nav_buttons):
                if i < len(nav_svgs):
                    ic = get_app_icon([], local_svg=nav_svgs[i])
                    btn.setIcon(ic)
                    if hasattr(self, "tab_widget") and i < self.tab_widget.count():
                        self.tab_widget.setTabIcon(i, ic)
        if hasattr(self, "sb_footer_dash"):
            self.sb_footer_dash.setIcon(get_app_icon([], local_svg="document-open.svg"))
        if hasattr(self, "sb_footer_settings"):
            self.sb_footer_settings.setIcon(get_app_icon([], local_svg="preferences-system.svg"))
        if hasattr(self, "btn_refresh_standings"):
            self.btn_refresh_standings.setIcon(get_app_icon(["view-refresh"], local_svg="view-refresh.svg"))
        if hasattr(self, "btn_export_html"):
            self.btn_export_html.setIcon(get_app_icon(["text-html"], local_svg="text-html.svg"))
        if hasattr(self, "btn_export_excel"):
            self.btn_export_excel.setIcon(get_app_icon(["spreadsheet"], local_svg="spreadsheet.svg"))
        if hasattr(self, "btn_pv_refresh"):
            self.btn_pv_refresh.setIcon(get_app_icon(["view-refresh"], local_svg="view-refresh.svg"))
        self._refresh_broadcast_preview()



    def keyPressEvent(self, event):
        """Forward rapid result keys (0-8, Backspace, Delete) to PairingTable whenever the Rounds tab is active."""
        if (
            hasattr(self, "tab_widget")
            and hasattr(self, "pairing_table")
            and self.tab_widget.currentIndex() == 2
        ):
            fw = QApplication.focusWidget()
            if not isinstance(fw, (QLineEdit, QTextEdit, QSpinBox)):
                rapid_keys = {
                    Qt.Key.Key_0, Qt.Key.Key_1, Qt.Key.Key_2, Qt.Key.Key_3,
                    Qt.Key.Key_4, Qt.Key.Key_5, Qt.Key.Key_6, Qt.Key.Key_7,
                    Qt.Key.Key_8, Qt.Key.Key_Backspace, Qt.Key.Key_Delete,
                    Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home, Qt.Key.Key_Tab,
                }
                if event.key() in rapid_keys or event.text().strip() in "012345678":
                    self.pairing_table.setFocus()
                    self.pairing_table.keyPressEvent(event)
                    return
        super().keyPressEvent(event)

    def closeEvent(self, event):

        if self.tournament.players and not getattr(self, "_updating_restart", False):

            reply = QMessageBox.question(

                self, "Çıkış",

                "Kaydetmeden çıkmak istediğinize emin misiniz?",

                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No

            )

            if reply == QMessageBox.StandardButton.No:

                event.ignore()

                return



        # Clean up server and tunnels on exit

        if self.server_thread:
            self.server_thread.stop()

        if self.cf_process:
            if os.name == 'nt':
                try:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.cf_process.pid)], shell=True, capture_output=True)
                except Exception:
                    pass
            else:
                self.cf_process.terminate()

        

        event.accept()

    def _create_broadcast_tab(self):
        self.broadcast_tab = QScrollArea()
        self.broadcast_tab.setWidgetResizable(True)
        bc_inner = QWidget()
        outer = QHBoxLayout(bc_inner)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(12)
        self.broadcast_tab.setWidget(bc_inner)

        # ── Left Column: Controls, Cloudflare Tunnel, QR Code, Log ──
        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        # Server Status & Links Card
        status_group = QGroupBox("Yayın Sunucusu & Cloudflare Tunnel")
        status_layout = QFormLayout(status_group)
        status_layout.setSpacing(8)

        self.lbl_server_status = QLabel("○ Kapalı")
        self.lbl_server_status.setStyleSheet("color: #f87171; font-weight: bold;")
        status_layout.addRow("Sunucu Durumu:", self.lbl_server_status)

        self._local_broadcast_url = ""
        self._public_broadcast_url = ""
        self._active_broadcast_url = ""

        self.lbl_local_url = QLabel("-")
        self.lbl_local_url.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_local_url.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse | Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_local_url.setOpenExternalLinks(False)
        self.lbl_local_url.linkActivated.connect(self._open_url_in_browser)
        status_layout.addRow("Yerel Ağ Linki:", self.lbl_local_url)

        self.lbl_ngrok_url = QLabel("-")
        self.lbl_ngrok_url.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_ngrok_url.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse | Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_ngrok_url.setOpenExternalLinks(False)
        self.lbl_ngrok_url.linkActivated.connect(self._open_url_in_browser)
        self.lbl_ngrok_url.setStyleSheet("color: #60a5fa; font-weight: bold;")
        status_layout.addRow("Cloudflare Linki:", self.lbl_ngrok_url)

        left_col.addWidget(status_group)

        # Controls Card
        ctrl_group = QGroupBox("Kontrol Paneli")
        ctrl_layout = QVBoxLayout(ctrl_group)
        ctrl_layout.setSpacing(8)

        self.btn_toggle_server = QPushButton("Web Sunucusunu Başlat")
        self.btn_toggle_server.setFixedHeight(38)
        self.btn_toggle_server.clicked.connect(self._toggle_server)
        ctrl_layout.addWidget(self.btn_toggle_server)

        self.btn_start_cf = QPushButton("Cloudflare Tunnel Başlat (İnternete Aç)")
        self.btn_start_cf.setFixedHeight(36)
        self.btn_start_cf.setProperty("secondary", True)
        self.btn_start_cf.clicked.connect(self._toggle_cloudflare_tunnel)
        ctrl_layout.addWidget(self.btn_start_cf)

        link_btn_row = QHBoxLayout()
        link_btn_row.setSpacing(8)
        self.btn_open_link = QPushButton("Tarayıcıda Aç")
        self.btn_open_link.setProperty("secondary", True)
        self.btn_open_link.setEnabled(False)
        self.btn_open_link.clicked.connect(self._open_active_broadcast_link)
        link_btn_row.addWidget(self.btn_open_link)

        self.btn_copy_link = QPushButton("Linki Kopyala")
        self.btn_copy_link.setProperty("secondary", True)
        self.btn_copy_link.setEnabled(False)
        self.btn_copy_link.clicked.connect(self._copy_broadcast_link)
        link_btn_row.addWidget(self.btn_copy_link)
        ctrl_layout.addLayout(link_btn_row)

        left_col.addWidget(ctrl_group)

        # QR Code Card (Live Broadcast Sharing)
        qr_group = QGroupBox("Salon Paylaşımı — QR Kod")
        qr_layout = QHBoxLayout(qr_group)
        self.lbl_qr_code = QLabel("Canlı yayın linki oluştuğunda\nQR kod burada görünecektir.")
        self.lbl_qr_code.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_qr_code.setFixedSize(156, 156)
        self.lbl_qr_code.setStyleSheet("border: 1px dashed #64748b; border-radius: 8px; color: #64748b; font-size: 11px;")
        qr_layout.addWidget(self.lbl_qr_code)

        qr_ctrl = QVBoxLayout()
        self.lbl_qr_hint = QLabel("Oyuncular telefon kamerasıyla okutup canlı eşlendirme, sıralama ve çapraz tabloyu anında görebilir.")
        self.lbl_qr_hint.setWordWrap(True)
        qr_ctrl.addWidget(self.lbl_qr_hint)
        self.btn_qr_poster = QPushButton("QR Afişi PDF Kaydet")
        self.btn_qr_poster.setProperty("secondary", True)
        self.btn_qr_poster.setEnabled(False)
        self.btn_qr_poster.clicked.connect(self._export_qr_poster_pdf)
        qr_ctrl.addWidget(self.btn_qr_poster)
        qr_ctrl.addStretch()
        qr_layout.addLayout(qr_ctrl, 1)
        left_col.addWidget(qr_group)

        # Connection Log
        log_group = QGroupBox("Bağlantı Günlüğü")
        log_layout = QVBoxLayout(log_group)
        self.txt_broadcast_log = QTextBrowser()
        self.txt_broadcast_log.setReadOnly(True)
        self.txt_broadcast_log.setOpenExternalLinks(False)
        self.txt_broadcast_log.setOpenLinks(False)
        self.txt_broadcast_log.anchorClicked.connect(lambda qurl: self._open_url_in_browser(qurl.toString()))
        self.txt_broadcast_log.setFixedHeight(105)
        self.txt_broadcast_log.setStyleSheet("font-family: Consolas, monospace; font-size: 11px; background: #090a0c; color: #22c55e;")
        log_layout.addWidget(self.txt_broadcast_log)
        left_col.addWidget(log_group)

        left_col.addStretch()
        outer.addLayout(left_col, 1)

        # ── Right Column: Live Web Broadcast Preview Panel ──
        preview_card = QFrame()
        preview_card.setProperty("card", True)
        preview_card.setMinimumWidth(340)
        pv_layout = QVBoxLayout(preview_card)
        pv_layout.setContentsMargins(14, 14, 14, 14)
        pv_layout.setSpacing(10)

        # Preview Header + Refresh
        pv_hdr = QHBoxLayout()
        pv_title = QLabel("Canlı Site Önizleme")
        pv_title.setStyleSheet("font-size: 14px; font-weight: 700;")
        pv_hdr.addWidget(pv_title)
        pv_hdr.addStretch()

        self._preview_mode = "standings"
        self.btn_pv_standings = QPushButton("Sıralama")
        self.btn_pv_standings.setProperty("secondary", True)
        self.btn_pv_standings.clicked.connect(lambda: self._set_preview_mode("standings"))
        pv_hdr.addWidget(self.btn_pv_standings)

        self.btn_pv_pairings = QPushButton("Eşlendirmeler")
        self.btn_pv_pairings.setProperty("ghost", True)
        self.btn_pv_pairings.clicked.connect(lambda: self._set_preview_mode("pairings"))
        pv_hdr.addWidget(self.btn_pv_pairings)

        self.btn_pv_refresh = QPushButton()
        self.btn_pv_refresh.setIcon(get_app_icon(["view-refresh"], local_svg="view-refresh.svg"))
        self.btn_pv_refresh.setIconSize(QSize(15, 15))
        self.btn_pv_refresh.setProperty("iconbtn", True)
        self.btn_pv_refresh.setToolTip("Önizlemeyi Yenile")
        self.btn_pv_refresh.setFixedSize(32, 30)
        self.btn_pv_refresh.clicked.connect(self._refresh_broadcast_preview)
        pv_hdr.addWidget(self.btn_pv_refresh)
        pv_layout.addLayout(pv_hdr)

        # Mini Browser Address Bar
        addr_bar = QFrame()
        addr_bar.setProperty("kpi", True)
        addr_layout = QHBoxLayout(addr_bar)
        addr_layout.setContentsMargins(10, 6, 10, 6)
        self.lbl_pv_dot = QLabel("○ Önizleme")
        self.lbl_pv_dot.setStyleSheet("font-size: 11px; font-weight: 700; color: #8b909a;")
        addr_layout.addWidget(self.lbl_pv_dot)
        self.lbl_pv_url = QLabel("Sunucu başlatılmadı")
        self.lbl_pv_url.setProperty("muted", True)
        addr_layout.addWidget(self.lbl_pv_url, 1)
        pv_layout.addWidget(addr_bar)

        # Rendered Live Preview Browser
        self.broadcast_preview = QTextBrowser()
        self.broadcast_preview.setReadOnly(True)
        self.broadcast_preview.setOpenExternalLinks(False)
        self.broadcast_preview.setOpenLinks(False)
        self.broadcast_preview.setMinimumHeight(380)
        pv_layout.addWidget(self.broadcast_preview, 1)

        outer.addWidget(preview_card, 1)

        self.tab_widget.addTab(self.broadcast_tab, get_app_icon(["broadcast", "applications-internet"], local_svg="broadcast.svg"), "Canlı Yayın")

    def _set_preview_mode(self, mode: str):
        self._preview_mode = mode
        if hasattr(self, "btn_pv_standings") and hasattr(self, "btn_pv_pairings"):
            self.btn_pv_standings.setProperty("secondary", mode == "standings")
            self.btn_pv_standings.setProperty("ghost", mode != "standings")
            self.btn_pv_pairings.setProperty("secondary", mode == "pairings")
            self.btn_pv_pairings.setProperty("ghost", mode != "pairings")
            for b in (self.btn_pv_standings, self.btn_pv_pairings):
                b.style().unpolish(b)
                b.style().polish(b)
        self._refresh_broadcast_preview()

    def _refresh_broadcast_preview(self):
        """Render a real-time Granite Monochrome preview of the live broadcast site."""
        if not hasattr(self, "broadcast_preview") or not hasattr(self, "tournament"):
            return
        import html as html_lib
        t = self.tournament
        active_url = self._get_active_broadcast_url()
        if self.server_thread:
            self.lbl_pv_dot.setText("● Canlı")
            self.lbl_pv_dot.setStyleSheet("font-size: 11px; font-weight: 700; color: #22c55e;")
            self.lbl_pv_url.setText(active_url or "http://127.0.0.1:8080")
        else:
            self.lbl_pv_dot.setText("○ Önizleme")
            self.lbl_pv_dot.setStyleSheet("font-size: 11px; font-weight: 700; color: #8b909a;")
            self.lbl_pv_url.setText("Sunucu kapalı — canlı veri önizlemesi")

        resolved = detect_system_theme() if self.current_theme == AppTheme.SYSTEM else self.current_theme.value
        is_light = (resolved == "light")
        bg = "#f8f9fa" if is_light else "#111316"
        card_bg = "#ffffff" if is_light else "#181b20"
        fg = "#18191c" if is_light else "#f3f4f6"
        muted = "#646a73" if is_light else "#8b909a"
        border = "#e4e6ea" if is_light else "#262930"

        latest_rnd = t.rounds[-1] if t.rounds else None
        rnd_num = latest_rnd.round_number if latest_rnd else t.current_round
        meta_html = (
            f"<div style='background:{card_bg}; border:1px solid {border}; border-radius:8px; padding:10px 12px; margin-bottom:10px;'>"
            f"<div style='font-size:14px; font-weight:700; color:{fg};'>{html_lib.escape(t.name or 'Yeni Turnuva')}</div>"
            f"<div style='font-size:11px; color:{muted}; margin-top:3px;'>"
            f"Tur {rnd_num}/{t.num_rounds} &nbsp;•&nbsp; {len(t.players)} Sporcu"
            f"</div></div>"
        )

        body_html = ""
        if self._preview_mode == "standings":
            standings = calculate_all_standings(t)
            tb_keys = t.tiebreak_order[:2]
            if not standings:
                body_html = f"<p style='color:{muted}; text-align:center; padding:24px;'>Henüz sporcu eklenmedi.</p>"
            else:
                th_tbs = "".join(f"<th align='center'>{html_lib.escape(tb.value)}</th>" for tb in tb_keys)
                rows = []
                for s in standings[:25]:
                    p = s["player"]
                    medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(s["rank"], str(s["rank"]))
                    td_tbs = "".join(
                        f"<td align='center' style='color:{muted};'>{s['tiebreaks'].get(tb, 0.0):.1f}</td>"
                        for tb in tb_keys
                    )
                    rows.append(
                        f"<tr>"
                        f"<td align='center'><b>{medal}</b></td>"
                        f"<td><b>{html_lib.escape(p.full_name)}</b>"
                        f"<br><span style='font-size:10px; color:{muted};'>{p.rating if p.rating > 0 else 'UKD’siz'}</span></td>"
                        f"<td align='center'><b>{s['score']:.1f}</b></td>"
                        f"{td_tbs}</tr>"
                    )
                more = f"<p style='font-size:10px; color:{muted}; text-align:center;'>+ {len(standings) - 25} sporcu daha...</p>" if len(standings) > 25 else ""
                body_html = (
                    f"<table width='100%' cellspacing='0' cellpadding='5' style='border-collapse:collapse; background:{card_bg}; font-size:11px;'>"
                    f"<tr style='border-bottom:1px solid {border}; color:{muted};'>"
                    f"<th align='center' width='36'>#</th><th align='left'>Sporcu</th>"
                    f"<th align='center' width='48'>Puan</th>{th_tbs}</tr>"
                    f"{''.join(rows)}</table>{more}"
                )
        else:
            if not latest_rnd or not latest_rnd.matches:
                body_html = f"<p style='color:{muted}; text-align:center; padding:24px;'>Henüz eşlendirme oluşturulmadı.</p>"
            else:
                res_map = {
                    MatchResult.NONE: "vs",
                    MatchResult.WHITE_WIN: "1 - 0",
                    MatchResult.BLACK_WIN: "0 - 1",
                    MatchResult.DRAW: "½ - ½",
                    MatchResult.BLACK_FORFEIT: "1 - 0 (H)",
                    MatchResult.WHITE_FORFEIT: "0 - 1 (H)",
                    MatchResult.DOUBLE_FORFEIT: "0 - 0 (H)",
                    MatchResult.BYE: "1 (BYE)",
                    MatchResult.HALF_POINT_BYE: "½ (BYE)",
                    MatchResult.ZERO_POINT_BYE: "0 (BYE)",
                }
                rows = []
                for m in latest_rnd.matches[:25]:
                    wp = t.get_player_by_id(m.white_id)
                    bp = t.get_player_by_id(m.black_id) if m.black_id != "BYE" else None
                    w_name = wp.full_name if wp else m.white_id
                    b_name = bp.full_name if bp else "BYE"
                    res_txt = res_map.get(m.result, "vs")
                    rows.append(
                        f"<tr>"
                        f"<td align='center' style='color:{muted};'><b>{m.board}</b></td>"
                        f"<td>{html_lib.escape(w_name)}</td>"
                        f"<td align='center'><b>{html_lib.escape(res_txt)}</b></td>"
                        f"<td align='right'>{html_lib.escape(b_name)}</td>"
                        f"</tr>"
                    )
                body_html = (
                    f"<div style='font-size:11px; color:{muted}; margin-bottom:6px;'><b>Tur {latest_rnd.round_number} Eşlendirmeleri</b></div>"
                    f"<table width='100%' cellspacing='0' cellpadding='5' style='border-collapse:collapse; background:{card_bg}; font-size:11px;'>"
                    f"<tr style='border-bottom:1px solid {border}; color:{muted};'>"
                    f"<th align='center' width='34'>M</th><th align='left'>Beyaz</th>"
                    f"<th align='center' width='66'>Sonuç</th><th align='right'>Siyah</th></tr>"
                    f"{''.join(rows)}</table>"
                )

        self.broadcast_preview.setHtml(
            f"<html><body style='background:{bg}; color:{fg}; font-family:Noto Sans, Cantarell, sans-serif; margin:6px;'>"
            f"{meta_html}{body_html}</body></html>"
        )



    def _toggle_server(self):

        if not self.server_thread:

            try:

                self.server_thread = LiveServerThread(self.tournament, port=8080)

                self.server_thread.log_signal.connect(self._on_ssh_log)

                self.server_thread.start()

                

                # Get local IP

                hostname = socket.gethostname()

                local_ip = socket.gethostbyname(hostname)

                local_url = f"http://{local_ip}:8080"
                self._local_broadcast_url = local_url
                self.lbl_local_url.setText(f'<a href="{local_url}" style="color: #60a5fa;">{local_url}</a>')
                self._update_broadcast_qr(local_url)

                

                self.lbl_server_status.setText("● Açık")

                self.lbl_server_status.setStyleSheet("color: #22c55e; font-weight: bold;")

                self.btn_toggle_server.setText("Web Sunucusunu Durdur")

                self.btn_copy_link.setEnabled(True)
                self.btn_open_link.setEnabled(True)
                self.status_bar.showMessage("Web sunucusu başlatıldı.", 3000)
                self._update_ui()

            except Exception as e:

                QMessageBox.critical(self, "Hata", f"Sunucu başlatılamadı: {e}")

        else:

            self.server_thread.stop()

            self.server_thread = None

            self.lbl_server_status.setText("○ Kapalı")

            self.lbl_server_status.setStyleSheet("color: #f87171; font-weight: bold;")

            self._local_broadcast_url = ""
            self.lbl_local_url.setText("-")

            self.btn_toggle_server.setText("Web Sunucusunu Başlat")

            self.btn_copy_link.setEnabled(bool(self._public_broadcast_url))
            self.btn_open_link.setEnabled(bool(self._public_broadcast_url))
            self.status_bar.showMessage("Web sunucusu durduruldu.", 3000)
            self._update_ui()

    def _open_url_in_browser(self, url: str):
        """Open URL reliably in system browser, stripping PyInstaller's LD_LIBRARY_PATH on Linux."""
        url = (url or "").strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            return
        try:
            if sys.platform.startswith("linux"):
                clean_env = os.environ.copy()
                orig_ld = clean_env.pop("LD_LIBRARY_PATH_ORIG", None)
                if orig_ld is not None:
                    clean_env["LD_LIBRARY_PATH"] = orig_ld
                else:
                    clean_env.pop("LD_LIBRARY_PATH", None)
                for var in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "PYTHONHOME", "PYTHONPATH"):
                    clean_env.pop(var, None)
                xdg = shutil.which("xdg-open")
                if xdg:
                    subprocess.Popen(
                        [xdg, url],
                        env=clean_env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    return
            if not QDesktopServices.openUrl(QUrl(url)):
                webbrowser.open(url)
        except Exception:
            try:
                webbrowser.open(url)
            except Exception:
                pass

    def _get_active_broadcast_url(self) -> str:
        return self._public_broadcast_url or self._local_broadcast_url or getattr(self, "_active_broadcast_url", "")

    def _open_active_broadcast_link(self):
        url = self._get_active_broadcast_url()
        if url:
            self._open_url_in_browser(url)

    def _copy_broadcast_link(self):
        url = self._get_active_broadcast_url()
        if url:
            QApplication.clipboard().setText(url)
            self.status_bar.showMessage(f"Link kopyalandı: {url}", 2500)



    def _on_ssh_log(self, text):
        self.txt_broadcast_log.append(text.strip())

    def _on_ssh_url_found(self, url):
        self._public_broadcast_url = url
        self.txt_broadcast_log.append(f"<b>✓ Link Tespit Edildi:</b> <a href='{url}'>{url}</a>")
        self.lbl_ngrok_url.setText(f'<a href="{url}" style="color: #60a5fa;">{url}</a>')
        self.btn_start_cf.setText("Cloudflare Aktif — Durdur")
        self.status_bar.showMessage(f"Cloudflare canlı yayın aktif: {url}", 5000)
        self.btn_copy_link.setEnabled(True)
        self.btn_open_link.setEnabled(True)
        self._update_broadcast_qr(url)
        self._refresh_broadcast_preview()

        if "trycloudflare.com" in url:
            self.txt_broadcast_log.append(
                "<br><span style='color: #fbbf24;'>💡 İpucu: Eğer 'Error 1033' görünürse tünelin oturması için 5-10 saniye bekleyin.</span>"
            )

    def _toggle_cloudflare_tunnel(self):
        if self.cf_process and self.cf_process.poll() is None:
            try:
                self.cf_process.terminate()
                self.cf_process.wait(timeout=3)
            except Exception:
                try:
                    self.cf_process.kill()
                except Exception:
                    pass
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(self.cf_process.pid)], shell=True, capture_output=True)
            self.cf_process = None
            self._public_broadcast_url = ""
            self.lbl_ngrok_url.setText("-")
            self.btn_start_cf.setText("Cloudflare Tunnel Başlat (İnternete Aç)")
            self.txt_broadcast_log.append("Cloudflare tüneli durduruldu.")
            self._refresh_broadcast_preview()
            return

        if not self.server_thread:
            # Automatically start local web server so 1 click launches everything
            self._toggle_server()
            if not self.server_thread:
                return

        port = getattr(self.server_thread, "port", 8080)
        target_url = f"http://127.0.0.1:{port}"
        cf_args = ["tunnel", "--no-autoupdate", "--protocol", "http2", "--url", target_url]

        if os.name == 'nt':
            try:
                subprocess.run(
                    ['taskkill', '/F', '/IM', 'cloudflared.exe', '/T'],
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except Exception:
                pass

        cf_path = shutil.which("cloudflared")
        if cf_path:
            self._run_cloudflare_process([cf_path] + cf_args)
            return

        bin_name = "cloudflared.exe" if os.name == "nt" else "cloudflared"
        user_bin = os.path.join(os.path.expanduser("~"), "SCTM_Data", "bin", bin_name)
        possible_paths = [
            user_bin,
            os.path.join(os.getcwd(), bin_name),
            os.path.join(os.getcwd(), "dist", bin_name),
        ]

        for local_exe in possible_paths:
            if (
                os.path.isfile(local_exe)
                and os.path.getsize(local_exe) >= 1_000_000
                and CloudflareDownloader._verify_executable(local_exe)
            ):
                self._run_cloudflare_process([local_exe] + cf_args)
                return

        # Automatically download official cloudflared for Windows / Linux / macOS on first run
        self.btn_start_cf.setEnabled(False)
        self.btn_start_cf.setText("cloudflared indiriliyor (%0)...")
        self.txt_broadcast_log.append(f"Resmi Cloudflare Tunnel (cloudflared) otomatik indiriliyor → {user_bin}")
        self.cf_dl = CloudflareDownloader()
        self.cf_dl.progress.connect(lambda pct: self.btn_start_cf.setText(f"cloudflared indiriliyor (%{pct})..."))
        self.cf_dl.finished.connect(
            lambda path: (
                self.btn_start_cf.setEnabled(True),
                self.txt_broadcast_log.append(f"<b>✓ Kurulum tamamlandı:</b> {path}"),
                self._run_cloudflare_process([path] + cf_args),
            )
        )
        self.cf_dl.error.connect(self._on_download_error)
        self.cf_dl.start()

    def _update_broadcast_qr(self, url: str):
        self._active_broadcast_url = url
        try:
            pix = generate_qr_pixmap(url, pixel_size=152)
            self.lbl_qr_code.setPixmap(pix)
            self.lbl_qr_code.setStyleSheet("border: 1px solid #cbd5e1; border-radius: 8px; background: #ffffff; padding: 4px;")
            self.btn_qr_poster.setEnabled(True)
        except Exception as e:
            self.txt_broadcast_log.append(f"QR kod oluşturulamadı: {e}")

    def _export_qr_poster_pdf(self):
        url = getattr(self, "_active_broadcast_url", "")
        if not url:
            QMessageBox.warning(self, "Uyarı", "Aktif bir canlı yayın bağlantısı yok.")
            return
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Canlı Yayın QR Afişi PDF Kaydet",
            f"{self.tournament.name}_CanliYayin_QR.pdf",
            "PDF Dosyası (*.pdf)"
        )
        if not filepath:
            return
        import html as html_lib
        qr_uri = generate_qr_data_uri(url, box_size=10, border=4)
        extra_html = (
            "<div style='text-align:center; margin-top:30px;'>"
            "<h2 style='border:none; font-size:16pt;'>Canlı Eşlendirme &amp; Sıralama Takibi</h2>"
            "<p style='font-size:11pt; color:#334155;'>Telefonunuzun kamerasıyla aşağıdaki QR kodu okutarak "
            "masa numaranızı, rakibinizi ve canlı puan durumunu anında görebilirsiniz.</p>"
            f"<div style='margin:25px 0;'><img src='{qr_uri}' width='320' height='320'/></div>"
            f"<p style='font-size:11pt; font-weight:bold; color:#1e3a5f;'>{html_lib.escape(url)}</p>"
            "</div>"
        )
        if export_pdf_report(self.tournament, filepath, report_type="qr_poster", extra_html=extra_html):
            QMessageBox.information(self, "Başarılı", "QR afişi PDF olarak kaydedildi!")
        else:
            QMessageBox.critical(self, "Hata", "QR afişi PDF oluşturulamadı!")

    def _on_download_error(self, err):
        self.btn_start_cf.setEnabled(True)
        self.btn_start_cf.setText("Cloudflare Tunnel Başlat (İnternete Aç)")
        self.txt_broadcast_log.append(f"İndirme Hatası: {err}")
        QMessageBox.warning(self, "Hata", f"Araç indirilemedi: {err}")

    def _run_cloudflare_process(self, cmd_list, is_npx=False):
        try:
            self.txt_broadcast_log.append(f"Cloudflare komutu çalıştırılıyor: {' '.join(cmd_list)}")

            popen_kwargs = dict(
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
            )
            if os.name == 'nt':
                popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

            self.cf_process = subprocess.Popen(cmd_list, **popen_kwargs)
            self.btn_start_cf.setText("Cloudflare Durdur")
            
            self.cf_reader = TunnelReader(self.cf_process)
            self.cf_reader.url_found.connect(self._on_ssh_url_found)
            self.cf_reader.log_received.connect(self._on_ssh_log)
            self.cf_reader.process_exited.connect(self._on_cf_process_exited)
            self.cf_reader.start()

        except Exception as e:
            self.txt_broadcast_log.append(f"HATA: {e}")
            self.btn_start_cf.setEnabled(True)
            self.btn_start_cf.setText("Cloudflare Tunnel Başlat (İnternete Aç)")
            QMessageBox.warning(self, "Cloudflare Hatası", f"Tünel başlatılamadı: {e}")

    def _on_cf_process_exited(self, rc: int):
        """Reset Cloudflare UI cleanly if cloudflared exits unexpectedly."""
        if self.cf_process is None:
            return
        self.cf_process = None
        self._public_broadcast_url = ""
        self.lbl_ngrok_url.setText("-")
        self.btn_start_cf.setEnabled(True)
        self.btn_start_cf.setText("Cloudflare Tunnel Başlat (İnternete Aç)")
        self.txt_broadcast_log.append(f"<span style='color:#f87171;'>Cloudflare tüneli sonlandı (çıkış kodu: {rc}).</span>")
        self._refresh_broadcast_preview()

