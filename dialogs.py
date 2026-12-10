"""
Dialog windows for the Swiss Chess Tournament Manager.
"""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGridLayout,
    QLineEdit, QSpinBox, QComboBox, QPushButton, QLabel, QGroupBox,
    QListWidget, QListWidgetItem, QDialogButtonBox, QCheckBox,
    QFileDialog, QMessageBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QScrollArea, QWidget
)
from datetime import datetime
from PyQt6.QtCore import Qt
from models import (
    Player, Team, Tournament, TournamentType, Title, TieBreakType,
    TSF_2025_DEFAULT_TIEBREAKS, MatchResult
)
from database import get_all_tournaments_info, delete_tournament_from_db
from fide_integration import search_fide_xml, fide_to_player
from PyQt6.QtGui import QIcon
import os
import sys

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


class TournamentDialog(QDialog):
    """Create or edit tournament settings."""

    def __init__(self, tournament: Tournament = None, parent=None):
        super().__init__(parent)
        self.tournament = tournament or Tournament()
        self.setWindowTitle("Turnuva Ayarları")
        self.setMinimumWidth(580)
        self.resize(600, 720)
        self._init_ui()
        self._load_data()

    def _init_ui(self):
        outer_layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 4, 4, 4)

        # Basic info
        info_group = QGroupBox("Turnuva Bilgileri")
        form = QFormLayout(info_group)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Turnuva adı...")
        form.addRow("Turnuva Adı:", self.name_edit)

        self.type_combo = QComboBox()
        self.type_combo.addItem("İsviçre Sistemi", TournamentType.SWISS)
        self.type_combo.addItem("Round-Robin (Berger)", TournamentType.ROUND_ROBIN)
        self.type_combo.addItem("Takım İsviçre", TournamentType.TEAM_SWISS)
        form.addRow("Turnuva Türü:", self.type_combo)

        self.date_edit = QLineEdit()
        self.date_edit.setPlaceholderText("GG.AA.YYYY")
        form.addRow("Tarih:", self.date_edit)

        self.location_edit = QLineEdit()
        form.addRow("Konum:", self.location_edit)

        self.arbiter_edit = QLineEdit()
        form.addRow("Hakem:", self.arbiter_edit)

        self.rounds_spin = QSpinBox()
        self.rounds_spin.setRange(1, 23)
        self.rounds_spin.setValue(7)
        form.addRow("Tur Sayısı:", self.rounds_spin)

        self.color_combo = QComboBox()
        self.color_combo.addItem("Beyaz (White)", "W")
        self.color_combo.addItem("Siyah (Black)", "B")
        form.addRow("1. Tur 1. Masa (Seed 1) Rengi:", self.color_combo)

        self.double_rr_check = QCheckBox("Çift Round-Robin")
        form.addRow("", self.double_rr_check)

        self.baku_acc_check = QCheckBox("Hızlandırılmış İsviçre (FIDE C.04.5 Baku Acceleration)")
        self.baku_acc_check.setToolTip("Kalabalık İsviçre turnuvalarında ilk turlarda üst yarıya sanal puan ekler.")
        form.addRow("", self.baku_acc_check)

        self.javafo_check = QCheckBox("Harici FIDE JaVaFo Motoru Kullan (Opsiyonel)")
        self.javafo_check.setToolTip("javafo.jar ve Java kuruluysa resmi FIDE JaVaFo motorunu kullanır; yoksa yerleşik FIDE Dutch motoruna düşer.")
        form.addRow("", self.javafo_check)

        jf_row = QHBoxLayout()
        self.javafo_path_edit = QLineEdit()
        self.javafo_path_edit.setPlaceholderText("Otomatik (~/SCTM_Data/bin/javafo.jar) veya dosya seçin...")
        jf_row.addWidget(self.javafo_path_edit)
        btn_jf = QPushButton("Seç...")
        btn_jf.clicked.connect(self._browse_javafo)
        jf_row.addWidget(btn_jf)
        form.addRow("JaVaFo (.jar):", jf_row)

        layout.addWidget(info_group)

        # Tiebreak settings
        tb_group = QGroupBox("Eşitlik Bozma Sıralaması")
        tb_layout = QVBoxLayout(tb_group)

        self.tb_list = QListWidget()
        self.tb_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.tb_list.setMinimumHeight(110)
        self.tb_list.setMaximumHeight(150)
        tb_layout.addWidget(self.tb_list)

        tb_btn_layout = QHBoxLayout()
        self.tb_add_btn = QPushButton("Ekle")
        self.tb_add_btn.clicked.connect(self._add_tiebreak)
        self.tb_remove_btn = QPushButton("Kaldır")
        self.tb_remove_btn.clicked.connect(self._remove_tiebreak)
        self.tb_remove_btn.setProperty("danger", True)
        self.tb_reset_btn = QPushButton("TSF 2025")
        self.tb_reset_btn.clicked.connect(self._reset_tiebreaks)
        self.tb_reset_btn.setProperty("secondary", True)

        tb_btn_layout.addWidget(self.tb_add_btn)
        tb_btn_layout.addWidget(self.tb_remove_btn)
        tb_btn_layout.addWidget(self.tb_reset_btn)
        tb_btn_layout.addStretch()
        tb_layout.addLayout(tb_btn_layout)

        layout.addWidget(tb_group)
        scroll.setWidget(container)
        outer_layout.addWidget(scroll, 1)

        # Buttons (always pinned cleanly at bottom)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        outer_layout.addWidget(buttons)

    def _load_data(self):
        self.name_edit.setText(self.tournament.name)
        idx = self.type_combo.findData(self.tournament.tournament_type)
        if idx >= 0:
            self.type_combo.setCurrentIndex(idx)
        self.date_edit.setText(self.tournament.date)
        self.location_edit.setText(self.tournament.location)
        self.arbiter_edit.setText(self.tournament.arbiter)
        self.rounds_spin.setValue(self.tournament.num_rounds)
        self.double_rr_check.setChecked(self.tournament.is_double_round_robin)
        self.baku_acc_check.setChecked(getattr(self.tournament, "use_baku_acceleration", False))
        self.javafo_check.setChecked(getattr(self.tournament, "use_javafo", False))
        self.javafo_path_edit.setText(getattr(self.tournament, "javafo_path", ""))
        idx_color = self.color_combo.findData(getattr(self.tournament, "first_round_color", "W"))
        if idx_color >= 0:
            self.color_combo.setCurrentIndex(idx_color)

        self.tb_list.clear()
        for tb in self.tournament.tiebreak_order:
            item = QListWidgetItem(f"{tb.value} — {tb.display_name}")
            item.setData(Qt.ItemDataRole.UserRole, tb)
            self.tb_list.addItem(item)

    def _add_tiebreak(self):
        current_tbs = set()
        for i in range(self.tb_list.count()):
            current_tbs.add(self.tb_list.item(i).data(Qt.ItemDataRole.UserRole))

        available = [tb for tb in TieBreakType if tb not in current_tbs]
        if not available:
            QMessageBox.information(self, "Bilgi", "Tüm tie-break sistemleri zaten ekli.")
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Tie-Break Ekle")
        layout = QVBoxLayout(dlg)
        combo = QComboBox()
        for tb in available:
            combo.addItem(f"{tb.value} — {tb.display_name}", tb)
        layout.addWidget(combo)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        layout.addWidget(btns)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            tb = combo.currentData()
            item = QListWidgetItem(f"{tb.value} — {tb.display_name}")
            item.setData(Qt.ItemDataRole.UserRole, tb)
            self.tb_list.addItem(item)

    def _remove_tiebreak(self):
        row = self.tb_list.currentRow()
        if row >= 0:
            self.tb_list.takeItem(row)

    def _reset_tiebreaks(self):
        self.tb_list.clear()
        for tb in TSF_2025_DEFAULT_TIEBREAKS:
            item = QListWidgetItem(f"{tb.value} — {tb.display_name}")
            item.setData(Qt.ItemDataRole.UserRole, tb)
            self.tb_list.addItem(item)

    def _browse_javafo(self):
        fp, _ = QFileDialog.getOpenFileName(self, "JaVaFo JAR Seç", "", "Java Archive (*.jar);;All Files (*)")
        if fp:
            self.javafo_path_edit.setText(fp)

    def _save_and_accept(self):
        self.tournament.name = self.name_edit.text() or "Yeni Turnuva"
        self.tournament.tournament_type = self.type_combo.currentData()
        self.tournament.date = self.date_edit.text()
        self.tournament.location = self.location_edit.text()
        self.tournament.arbiter = self.arbiter_edit.text()
        self.tournament.num_rounds = self.rounds_spin.value()
        self.tournament.is_double_round_robin = self.double_rr_check.isChecked()
        self.tournament.use_baku_acceleration = self.baku_acc_check.isChecked()
        self.tournament.use_javafo = self.javafo_check.isChecked()
        self.tournament.javafo_path = self.javafo_path_edit.text().strip()
        self.tournament.first_round_color = self.color_combo.currentData() or "W"

        self.tournament.tiebreak_order = []
        for i in range(self.tb_list.count()):
            tb = self.tb_list.item(i).data(Qt.ItemDataRole.UserRole)
            self.tournament.tiebreak_order.append(tb)

        self.accept()

    def get_tournament(self) -> Tournament:
        return self.tournament


class PlayerDialog(QDialog):
    """Add or edit a player."""

    def __init__(self, player: Player = None, teams: list[Team] = None, parent=None):
        super().__init__(parent)
        self.player = player or Player()
        self.teams = teams or []
        self.setWindowTitle("Oyuncu Düzenle" if player else "Oyuncu Ekle")
        self.setMinimumWidth(460)
        self.resize(480, 620)
        self._init_ui()
        self._load_data()

    def _init_ui(self):
        outer_layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        form = QFormLayout(container)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ad")
        form.addRow("Ad:", self.name_edit)

        self.surname_edit = QLineEdit()
        self.surname_edit.setPlaceholderText("Soyad")
        form.addRow("Soyad:", self.surname_edit)

        self.rating_spin = QSpinBox()
        self.rating_spin.setRange(0, 3000)
        self.rating_spin.setToolTip("Eğer UKD veya ELO girilirse otomatik hesaplanır.")
        form.addRow("Rating:", self.rating_spin)

        self.ukd_spin = QSpinBox()
        self.ukd_spin.setRange(0, 3000)
        form.addRow("UKD:", self.ukd_spin)

        self.elo_spin = QSpinBox()
        self.elo_spin.setRange(0, 3500)
        form.addRow("ELO:", self.elo_spin)

        self.registered_check = QCheckBox("Kayıt Tamamlandı")
        form.addRow("", self.registered_check)

        self.title_combo = QComboBox()
        for t in Title:
            label = t.value if t != Title.NONE else "(Yok)"
            self.title_combo.addItem(label, t)
        form.addRow("Ünvan:", self.title_combo)

        self.club_edit = QLineEdit()
        form.addRow("Kulüp:", self.club_edit)

        self.birth_spin = QSpinBox()
        self.birth_spin.setRange(0, 2026)
        self.birth_spin.setSpecialValueText("—")
        form.addRow("Doğum Yılı:", self.birth_spin)

        self.fide_edit = QLineEdit()
        self.fide_edit.setPlaceholderText("FIDE ID")
        form.addRow("FIDE ID:", self.fide_edit)

        self.gender_combo = QComboBox()
        self.gender_combo.addItem("Belirtilmedi", "")
        self.gender_combo.addItem("Erkek (M)", "M")
        self.gender_combo.addItem("Kadın (F)", "F")
        form.addRow("Cinsiyet:", self.gender_combo)

        self.fed_edit = QLineEdit()
        self.fed_edit.setMaxLength(3)
        self.fed_edit.setPlaceholderText("TUR")
        form.addRow("Federasyon:", self.fed_edit)

        self.k_combo = QComboBox()
        self.k_combo.addItem("Otomatik (FIDE B.02)", 0)
        self.k_combo.addItem("K = 40 (Genç / Yeni)", 40)
        self.k_combo.addItem("K = 20 (Standart)", 20)
        self.k_combo.addItem("K = 10 (2400+)", 10)
        form.addRow("K-Faktörü:", self.k_combo)

        self.req_byes_edit = QLineEdit()
        self.req_byes_edit.setPlaceholderText("Örn: 3:H, 5:Z (H=Yarım, Z=Sıfır puan bye)")
        self.req_byes_edit.setToolTip("İstek üzerine planlı bye turları. Örnek: '2:H, 4:Z'")
        form.addRow("Planlı Bye:", self.req_byes_edit)

        self.team_combo = QComboBox()
        self.team_combo.addItem("(Takım yok)", "")
        for team in self.teams:
            self.team_combo.addItem(team.name, team.id)
        form.addRow("Takım:", self.team_combo)

        scroll.setWidget(container)
        outer_layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        outer_layout.addWidget(buttons)

    def _load_data(self):
        self.name_edit.setText(self.player.name)
        self.surname_edit.setText(self.player.surname)
        self.rating_spin.setValue(self.player.rating)
        self.ukd_spin.setValue(self.player.ukd)
        self.elo_spin.setValue(self.player.elo)
        self.registered_check.setChecked(self.player.is_registered)
        idx = self.title_combo.findData(self.player.title)
        if idx >= 0:
            self.title_combo.setCurrentIndex(idx)
        self.club_edit.setText(self.player.club)
        self.birth_spin.setValue(self.player.birth_year)
        self.fide_edit.setText(self.player.fide_id)
        g_idx = self.gender_combo.findData((getattr(self.player, "gender", "") or "").upper())
        if g_idx >= 0:
            self.gender_combo.setCurrentIndex(g_idx)
        self.fed_edit.setText((getattr(self.player, "federation", "TUR") or "TUR").upper())
        k_idx = self.k_combo.findData(getattr(self.player, "k_factor", 0))
        if k_idx >= 0:
            self.k_combo.setCurrentIndex(k_idx)
        req_byes = getattr(self.player, "requested_byes", None) or {}
        if req_byes:
            bye_str = ", ".join(f"{r}:{code}" for r, code in sorted(req_byes.items(), key=lambda x: int(x[0])))
            self.req_byes_edit.setText(bye_str)
        team_idx = self.team_combo.findData(self.player.team_id)
        if team_idx >= 0:
            self.team_combo.setCurrentIndex(team_idx)

    def _save_and_accept(self):
        self.player.name = self.name_edit.text()
        self.player.surname = self.surname_edit.text()
        self.player.rating = self.rating_spin.value()
        self.player.ukd = self.ukd_spin.value()
        self.player.elo = self.elo_spin.value()
        self.player.is_registered = self.registered_check.isChecked()
        self.player.update_rating() # Updates rating if ukd/elo are larger and rating wasn't manually set larger
        self.player.title = self.title_combo.currentData()
        self.player.club = self.club_edit.text()
        self.player.birth_year = self.birth_spin.value()
        self.player.fide_id = self.fide_edit.text()
        self.player.gender = self.gender_combo.currentData() or ""
        self.player.federation = (self.fed_edit.text().strip().upper() or "TUR")[:3]
        self.player.k_factor = int(self.k_combo.currentData() or 0)
        parsed_byes = {}
        raw_byes = self.req_byes_edit.text().strip()
        if raw_byes:
            for token in raw_byes.split(","):
                part = token.strip()
                if not part:
                    continue
                if ":" in part:
                    r_s, c_s = part.split(":", 1)
                    try:
                        r_num = int(r_s.strip())
                        c_val = c_s.strip().upper()
                        if r_num > 0 and c_val in ("H", "Z"):
                            parsed_byes[r_num] = c_val
                    except ValueError:
                        pass
                else:
                    try:
                        r_num = int(part)
                        if r_num > 0:
                            parsed_byes[r_num] = "H"
                    except ValueError:
                        pass
        self.player.requested_byes = parsed_byes
        self.player.team_id = self.team_combo.currentData() or ""
        self.accept()

    def get_player(self) -> Player:
        return self.player


class TeamDialog(QDialog):
    """Add or edit a team."""

    def __init__(self, team: Team = None, parent=None):
        super().__init__(parent)
        self.team = team or Team()
        self.setWindowTitle("Takım Düzenle" if team else "Takım Ekle")
        self.setMinimumWidth(350)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_edit = QLineEdit()
        self.name_edit.setText(self.team.name)
        self.name_edit.setPlaceholderText("Takım adı")
        form.addRow("Takım Adı:", self.name_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save_and_accept(self):
        self.team.name = self.name_edit.text() or "Takım"
        self.accept()

    def get_team(self) -> Team:
        return self.team


class FideSearchDialog(QDialog):
    """Search FIDE XML rating list and import players."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("FIDE Rating Listesinden Oyuncu Ara")
        self.setMinimumSize(650, 450)
        self.selected_players: list[Player] = []
        self.fide_filepath = ""
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)

        file_layout = QHBoxLayout()
        self.file_label = QLabel("FIDE XML dosyası seçilmedi")
        file_btn = QPushButton("XML Seç")
        file_btn.setProperty("secondary", True)
        file_btn.clicked.connect(self._select_file)
        file_layout.addWidget(self.file_label, 1)
        file_layout.addWidget(file_btn)
        layout.addLayout(file_layout)

        search_layout = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("İsim veya FIDE ID ile ara...")
        self.search_edit.returnPressed.connect(self._search)
        search_btn = QPushButton("Ara")
        search_btn.clicked.connect(self._search)
        search_layout.addWidget(self.search_edit, 1)
        search_layout.addWidget(search_btn)
        layout.addLayout(search_layout)

        self.results_table = QTableWidget()
        self.results_table.setColumnCount(5)
        self.results_table.setHorizontalHeaderLabels(["İsim", "FIDE ID", "Rating", "Ünvan", "Ülke"])
        self.results_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.results_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.results_table.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        layout.addWidget(self.results_table)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._import_selected)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _select_file(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "FIDE XML Rating Listesi", "", "XML Files (*.xml);;All Files (*)"
        )
        if filepath:
            self.fide_filepath = filepath
            self.file_label.setText(filepath.split("/")[-1].split("\\")[-1])

    def _search(self):
        if not self.fide_filepath:
            QMessageBox.warning(self, "Uyarı", "Önce bir FIDE XML dosyası seçin.")
            return

        query = self.search_edit.text().strip()
        if not query:
            return

        results = search_fide_xml(self.fide_filepath, query)
        self.results_table.setRowCount(len(results))

        for row, data in enumerate(results):
            self.results_table.setItem(row, 0, QTableWidgetItem(data.get('name', '')))
            self.results_table.setItem(row, 1, QTableWidgetItem(data.get('fide_id', '')))
            self.results_table.setItem(row, 2, QTableWidgetItem(str(data.get('rating', 0))))
            self.results_table.setItem(row, 3, QTableWidgetItem(data.get('title', '')))
            self.results_table.setItem(row, 4, QTableWidgetItem(data.get('country', '')))

        self._search_results = results

    def _import_selected(self):
        selected_rows = set()
        for item in self.results_table.selectedItems():
            selected_rows.add(item.row())

        if hasattr(self, '_search_results'):
            for row in selected_rows:
                if row < len(self._search_results):
                    player = fide_to_player(self._search_results[row])
                    self.selected_players.append(player)

        self.accept()

    def get_selected_players(self) -> list[Player]:
        return self.selected_players


class PlayerListImportDialog(QDialog):
    """Import players from CSV, Excel (.xlsx), or tab-separated text files."""

    # Column name aliases for auto-detection (Turkish + English)
    _ALIASES = {
        "name": ["ad", "adı", "name", "first name", "firstname", "isim"],
        "surname": ["soyad", "soyadı", "soyadi", "soyisim", "surname", "last name", "lastname"],
        "rating": ["rating", "rtg", "puan", "derece"],
        "ukd": ["ukd"],
        "elo": ["elo"],
        "title": ["unvan", "ünvan", "title", "tit"],
        "club": ["kulüp", "kulup", "club", "team", "takım", "takim"],
        "fide_id": ["fide id", "fide_id", "fideid", "fide no", "fide"],
        "birth_year": ["doğum yılı", "dogum yili", "birth year", "birthyear", "yıl", "yil", "born"],
    }

    def __init__(self, parent=None, initial_filepath: str = None):
        super().__init__(parent)
        self.setWindowTitle("Oyuncu Listesi İçe Aktar")
        self.setMinimumSize(800, 550)
        self.imported_players: list[Player] = []
        self._raw_data: list[dict] = []
        self._col_mapping: dict[str, str] = {}
        self._init_ui()
        if initial_filepath:
            self._load_file(initial_filepath)

    def _init_ui(self):
        layout = QVBoxLayout(self)

        # File selection
        file_layout = QHBoxLayout()
        self.file_label = QLabel("Dosya seçilmedi")
        file_btn = QPushButton("Dosya Seç")
        file_btn.clicked.connect(self._select_file)
        file_layout.addWidget(self.file_label, 1)
        file_layout.addWidget(file_btn)
        layout.addLayout(file_layout)

        # Info label
        self.info_label = QLabel("Desteklenen formatlar: CSV, Excel (.xlsx), TXT/TSV (sekme ayrılmış), NAT (.nat)")
        self.info_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(self.info_label)

        # Column mapping group
        map_group = QGroupBox("Sütun Eşleştirme")
        map_layout = QFormLayout(map_group)

        self.map_combos: dict[str, QComboBox] = {}
        field_labels = {
            "name": "Ad:", "surname": "Soyad:", "rating": "Rating:",
            "ukd": "UKD:", "elo": "ELO:",
            "title": "Ünvan:", "club": "Kulüp:", "fide_id": "FIDE ID:",
            "birth_year": "Doğum Yılı:",
        }
        for key, label in field_labels.items():
            combo = QComboBox()
            combo.addItem("(Atla)", "")
            self.map_combos[key] = combo
            map_layout.addRow(label, combo)

        layout.addWidget(map_group)

        # Preview table
        preview_group = QGroupBox("Önizleme")
        preview_layout = QVBoxLayout(preview_group)
        self.preview_table = QTableWidget()
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview_table.verticalHeader().setVisible(False)
        preview_layout.addWidget(self.preview_table)
        self.preview_count = QLabel("0 oyuncu bulundu")
        preview_layout.addWidget(self.preview_count)
        layout.addWidget(preview_group)

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._do_import)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _select_file(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Oyuncu Listesi Seç", "",
            "Tüm Desteklenen (*.csv *.xlsx *.txt *.tsv *.nat);;CSV (*.csv);;Excel (*.xlsx);;Text (*.txt *.tsv);;NAT (*.nat)"
        )
        if filepath:
            self._load_file(filepath)

    def _load_file(self, filepath: str):
        basename = filepath.replace("\\", "/").split("/")[-1]
        self.file_label.setText(basename)

        try:
            if filepath.lower().endswith(".xlsx"):
                self._raw_data = self._read_excel(filepath)
            elif filepath.lower().endswith(".nat"):
                self._raw_data = self._read_nat(filepath)
            else:
                self._raw_data = self._read_csv(filepath)
        except Exception as e:
            QMessageBox.critical(self, "Hata", f"Dosya okunamadı:\n{e}")
            return

        if not self._raw_data:
            QMessageBox.warning(self, "Uyarı", "Dosyada veri bulunamadı.")
            return

        self._setup_column_mapping()
        self._update_preview()
        self._update_preview()

    def _read_csv(self, filepath: str) -> list[dict]:
        """Read CSV or TSV file. Auto-detects delimiter."""
        import csv
        rows = []
        with open(filepath, "r", encoding="utf-8-sig") as f:
            sample = f.read(2048)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(f, dialect=dialect)
            for row in reader:
                rows.append(row)
        return rows

    def _read_nat(self, filepath: str) -> list[dict]:
        """Read TSF / Swiss-Manager .nat player list file.
        Supports fixed-width column layouts and delimited formats,
        handling Windows Turkish (CP1254) and UTF-8 encodings.
        """
        import re
        encodings = ["utf-8-sig", "cp1254", "iso-8859-9", "latin-1"]
        content = None
        for enc in encodings:
            try:
                with open(filepath, "r", encoding=enc) as f:
                    content = f.read()
                break
            except (UnicodeDecodeError, LookupError):
                continue

        if not content:
            return []

        lines = [line.rstrip("\r\n") for line in content.splitlines() if line.strip()]
        if not lines:
            return []

        rows = []
        for line in lines:
            clean_line = line.strip()
            if clean_line.startswith(("-", "=", "#", "*")):
                continue
            lower_line = clean_line.lower()
            if "soyad" in lower_line and ("elo" in lower_line or "ukd" in lower_line or "ad" in lower_line):
                continue

            # Standard TSF fixed-width column format:
            # SNo (0:10), Soyad (10:30), Ad (30:53), ELO (53:58), UKD (58:65), Kulüp (65:)
            if len(line) >= 30:
                sno = line[0:10].strip()
                soyad = line[10:30].strip() if len(line) >= 10 else ""
                ad = line[30:53].strip() if len(line) >= 30 else ""
                elo = line[53:58].strip() if len(line) >= 53 else ""
                ukd = line[58:65].strip() if len(line) >= 58 else ""
                club = line[65:].strip() if len(line) >= 65 else ""

                if soyad or ad:
                    rows.append({
                        "No": sno,
                        "Soyad": soyad,
                        "Ad": ad,
                        "ELO": elo,
                        "UKD": ukd,
                        "Kulüp": club,
                    })
                    continue

            # Fallback: delimiter-separated
            parts = [p.strip() for p in re.split(r'[\t;,|]+', clean_line) if p.strip()]
            if len(parts) >= 2:
                rows.append({
                    "No": parts[0] if parts[0].isdigit() else "",
                    "Soyad": parts[1] if len(parts) > 1 else "",
                    "Ad": parts[2] if len(parts) > 2 else "",
                    "ELO": parts[3] if len(parts) > 3 else "0",
                    "UKD": parts[4] if len(parts) > 4 else "0",
                    "Kulüp": parts[5] if len(parts) > 5 else "",
                })

        return rows

    def _read_excel(self, filepath: str) -> list[dict]:
        """Read Excel .xlsx file using openpyxl."""
        try:
            from openpyxl import load_workbook
        except ImportError:
            QMessageBox.critical(self, "Hata", "openpyxl yüklü değil.\npip install openpyxl")
            return []

        wb = load_workbook(filepath, read_only=True, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)

        headers = next(rows_iter, None)
        if not headers:
            return []
        headers = [str(h).strip() if h else f"Col{i}" for i, h in enumerate(headers)]

        data = []
        for row in rows_iter:
            if all(v is None for v in row):
                continue
            entry = {}
            for i, val in enumerate(row):
                if i < len(headers):
                    if val is None:
                        entry[headers[i]] = ""
                    elif isinstance(val, float) and val.is_integer():
                        entry[headers[i]] = str(int(val))
                    else:
                        entry[headers[i]] = str(val).strip()
            data.append(entry)
        wb.close()
        return data

    def _setup_column_mapping(self):
        """Populate column mapping combos and auto-detect matches."""
        if not self._raw_data:
            return

        file_columns = list(self._raw_data[0].keys())

        for key, combo in self.map_combos.items():
            combo.clear()
            combo.addItem("(Atla)", "")
            for col in file_columns:
                combo.addItem(col, col)

            # Auto-detect
            aliases = self._ALIASES.get(key, [])
            matched = False
            for col in file_columns:
                col_lower = col.replace("İ", "i").replace("I", "ı").lower().strip()
                if col_lower in aliases:
                    idx = combo.findData(col)
                    if idx >= 0:
                        combo.setCurrentIndex(idx)
                        matched = True
                        break

            # Fallback: try partial match
            if not matched:
                for col in file_columns:
                    col_lower = col.replace("İ", "i").replace("I", "ı").lower().strip()
                    if key == "name" and "soy" in col_lower:
                        continue
                    if key == "fide_id" and "fide" not in col_lower:
                        continue
                    if col_lower in ["no", "sno", "sira", "sıra", "sn", "#", "nr", "numara"]:
                        continue
                    for alias in aliases:
                        if alias in col_lower or (len(col_lower) >= 3 and col_lower in alias):
                            idx = combo.findData(col)
                            if idx >= 0:
                                combo.setCurrentIndex(idx)
                                matched = True
                                break
                    if matched:
                        break

        # Connect change signals for live preview
        for combo in self.map_combos.values():
            combo.currentIndexChanged.connect(self._update_preview)

    def _get_mapping(self) -> dict[str, str]:
        """Get current field->column mapping."""
        mapping = {}
        for key, combo in self.map_combos.items():
            col = combo.currentData()
            if col:
                mapping[key] = col
        return mapping

    @staticmethod
    def _parse_int_field(raw) -> int:
        """Safely parse integer ratings/years from Excel/CSV/NAT strings.
        Handles floats like '1500.0' or '1500,0' -> 1500, AND thousands separators like '1.500' -> 1500.
        """
        if raw is None:
            return 0
        if isinstance(raw, (int, float)):
            return int(round(raw))
        s = str(raw).strip()
        if not s:
            return 0
        # Check for decimal point with 1 or 2 digits (e.g. '1500.0', '1500.00', '1500,0')
        import re
        m_dec = re.fullmatch(r'(\d+)[.,](\d{1,2})', s)
        if m_dec:
            return int(m_dec.group(1))
        # Otherwise treat '.' / ',' as thousands separator (e.g. '1.500', '2,100')
        cleaned = s.replace(".", "").replace(",", "").strip()
        try:
            return int(cleaned)
        except (ValueError, TypeError):
            try:
                return int(round(float(s.replace(",", "."))))
            except (ValueError, TypeError):
                return 0

    def _parse_players(self) -> list[Player]:
        """Parse raw data into Player objects using current mapping."""
        mapping = self._get_mapping()
        players = []

        for row in self._raw_data:
            name = row.get(mapping.get("name", ""), "").strip()
            surname = row.get(mapping.get("surname", ""), "").strip()

            # Skip empty rows
            if not name and not surname:
                continue

            rating = self._parse_int_field(row.get(mapping.get("rating", ""), ""))
            ukd = self._parse_int_field(row.get(mapping.get("ukd", ""), ""))
            elo = self._parse_int_field(row.get(mapping.get("elo", ""), ""))

            if rating == 0:
                rating = max(elo, ukd) if (elo or ukd) else 0

            title_str = row.get(mapping.get("title", ""), "").strip().upper()
            title = Title.NONE
            for t in Title:
                if t.value == title_str:
                    title = t
                    break

            club = row.get(mapping.get("club", ""), "").strip()
            raw_fide = row.get(mapping.get("fide_id", ""), "").strip()
            if raw_fide.endswith(".0") and raw_fide[:-2].isdigit():
                raw_fide = raw_fide[:-2]
            fide_id = raw_fide

            birth_year = self._parse_int_field(row.get(mapping.get("birth_year", ""), ""))

            player = Player(
                name=name, surname=surname, rating=rating,
                ukd=ukd, elo=elo,
                title=title, club=club, fide_id=fide_id,
                birth_year=birth_year,
            )
            player.update_rating()
            players.append(player)

        return players

    def _update_preview(self):
        """Refresh preview table based on current column mapping."""
        players = self._parse_players()
        headers = ["Ad", "Soyad", "Rating", "UKD", "ELO", "Ünvan", "Kulüp", "FIDE ID"]
        self.preview_table.setColumnCount(len(headers))
        self.preview_table.setHorizontalHeaderLabels(headers)
        self.preview_table.setRowCount(min(len(players), 50))

        for row, p in enumerate(players[:50]):
            self.preview_table.setItem(row, 0, QTableWidgetItem(p.name))
            self.preview_table.setItem(row, 1, QTableWidgetItem(p.surname))
            self.preview_table.setItem(row, 2, QTableWidgetItem(str(p.rating) if p.rating > 0 else ""))
            self.preview_table.setItem(row, 3, QTableWidgetItem(str(p.ukd) if p.ukd > 0 else ""))
            self.preview_table.setItem(row, 4, QTableWidgetItem(str(p.elo) if p.elo > 0 else ""))
            self.preview_table.setItem(row, 5, QTableWidgetItem(p.display_title))
            self.preview_table.setItem(row, 6, QTableWidgetItem(p.club))
            self.preview_table.setItem(row, 7, QTableWidgetItem(p.fide_id))

        self.preview_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.preview_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        suffix = " (ilk 50 gösteriliyor)" if len(players) > 50 else ""
        self.preview_count.setText(f"{len(players)} oyuncu bulundu{suffix}")

    def _do_import(self):
        self.imported_players = self._parse_players()
        if not self.imported_players:
            QMessageBox.warning(self, "Uyarı", "İçe aktarılacak oyuncu bulunamadı.")
            return
        self.accept()

    def get_players(self) -> list[Player]:
        return self.imported_players


class PlayerDetailsDialog(QDialog):
    """View player details and match history."""

    def __init__(self, player: Player, tournament: Tournament, parent=None):
        super().__init__(parent)
        self.player = player
        self.tournament = tournament
        self.setWindowTitle(f"Oyuncu Detayları: {player.full_name}")
        self.setMinimumSize(600, 400)
        self._init_ui()

    def _init_ui(self):
        from models import calculate_fide_rating_delta, get_fide_k_factor, MatchResult
        from tiebreak import calculate_all_standings, calculate_player_performance

        layout = QVBoxLayout(self)

        # Compute FIDE standings, live rating delta & TPR via shared single source of truth
        standings = calculate_all_standings(self.tournament)
        my_entry = next((s for s in standings if s["player"].id == self.player.id), None)
        my_rank = my_entry["rank"] if my_entry else "—"
        my_score = my_entry["score"] if my_entry else self.tournament.get_player_score(self.player.id)
        my_tbs = my_entry["tiebreaks"] if my_entry else {}

        rated_opps = []
        rated_score = 0.0
        total_delta = 0.0
        self._match_deltas = {}
        for rnd in self.tournament.rounds:
            for m in rnd.matches:
                if m.white_id != self.player.id and m.black_id != self.player.id:
                    continue
                if m.result.is_decided and m.result.is_played and not m.is_bye:
                    is_w = (m.white_id == self.player.id)
                    opp = self.tournament.get_player_by_id(m.black_id if is_w else m.white_id)
                    if opp and opp.rating > 0:
                        sc = m.result.white_score if is_w else m.result.black_score
                        rated_opps.append(opp.rating)
                        rated_score += sc
                        if self.player.rating > 0:
                            d = calculate_fide_rating_delta(self.player, opp.rating, sc)
                            total_delta += d
                            self._match_deltas[(rnd.round_number, m.board)] = d
                break

        perf_val = int(calculate_player_performance(rated_opps, rated_score)) if rated_opps else None
        k_val = get_fide_k_factor(self.player) if self.player.rating > 0 else None
        live_rtg = round(self.player.rating + total_delta, 1) if self.player.rating > 0 else None

        # Player Info Group
        info_group = QGroupBox("Kişisel Bilgiler & FIDE Performans")
        info_layout = QGridLayout(info_group)

        info_layout.addWidget(QLabel("<b>İsim Soyisim:</b>"), 0, 0)
        info_layout.addWidget(QLabel(self.player.full_name), 0, 1)

        info_layout.addWidget(QLabel("<b>Sıra / Puan:</b>"), 0, 2)
        info_layout.addWidget(QLabel(f"#{my_rank}  •  {my_score:.1f} puan"), 0, 3)

        info_layout.addWidget(QLabel("<b>Rating:</b>"), 1, 0)
        rtg_txt = f"{self.player.rating} (K={k_val})" if self.player.rating > 0 else "—"
        info_layout.addWidget(QLabel(rtg_txt), 1, 1)

        info_layout.addWidget(QLabel("<b>Canlı Rating (ΔR):</b>"), 1, 2)
        if live_rtg is not None:
            sign = "+" if total_delta > 0 else ""
            live_txt = f"{live_rtg:.1f} ({sign}{total_delta:.1f})"
        else:
            live_txt = "—"
        info_layout.addWidget(QLabel(live_txt), 1, 3)

        info_layout.addWidget(QLabel("<b>Ünvan / FIDE ID:</b>"), 2, 0)
        id_parts = [x for x in (self.player.display_title, self.player.fide_id) if x]
        info_layout.addWidget(QLabel(" • ".join(id_parts) if id_parts else "—"), 2, 1)

        info_layout.addWidget(QLabel("<b>Performans (TPR):</b>"), 2, 2)
        info_layout.addWidget(QLabel(str(perf_val) if perf_val is not None else "—"), 2, 3)

        info_layout.addWidget(QLabel("<b>Kulüp:</b>"), 3, 0)
        info_layout.addWidget(QLabel(self.player.club if self.player.club else "—"), 3, 1)

        tb_str = "  |  ".join(f"{tb.value}: {my_tbs.get(tb, 0.0):.1f}" for tb in self.tournament.tiebreak_order)
        info_layout.addWidget(QLabel("<b>Eşitlik Bozma:</b>"), 3, 2)
        tb_lbl = QLabel(tb_str or "—")
        tb_lbl.setWordWrap(True)
        info_layout.addWidget(tb_lbl, 3, 3)

        layout.addWidget(info_group)

        # Match History Group
        history_group = QGroupBox("Maç Geçmişi")
        history_layout = QVBoxLayout(history_group)

        self.history_table = QTableWidget()
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.history_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.history_table.verticalHeader().setVisible(False)

        columns = ["Tur", "Masa", "Renk", "Rakip", "Rakip Rtg", "Sonuç", "ΔR"]
        self.history_table.setColumnCount(len(columns))
        self.history_table.setHorizontalHeaderLabels(columns)

        self._populate_history()
        history_layout.addWidget(self.history_table)
        layout.addWidget(history_group)

        # Close button
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _populate_history(self):
        matches_data = []
        for rnd in self.tournament.rounds:
            for m in rnd.matches:
                if m.white_id == self.player.id or m.black_id == self.player.id:
                    matches_data.append((rnd.round_number, m))
                    break

        self.history_table.setRowCount(len(matches_data))
        for row, (rnd_num, match) in enumerate(matches_data):
            is_white = match.white_id == self.player.id

            # Tur
            item = QTableWidgetItem(str(rnd_num))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.history_table.setItem(row, 0, item)

            # Masa
            item = QTableWidgetItem(str(match.board))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.history_table.setItem(row, 1, item)

            # Renk
            color_text = "Beyaz" if is_white else "Siyah"
            if match.is_bye:
                color_text = "—"
            item = QTableWidgetItem(color_text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.history_table.setItem(row, 2, item)

            # Rakip & Rakip Rtg
            if match.is_bye:
                opp_name = "BYE"
                opp_rtg = "—"
            else:
                opp_id = match.black_id if is_white else match.white_id
                opp = self.tournament.get_player_by_id(opp_id)
                opp_name = opp.full_name if opp else "Bilinmiyor"
                opp_rtg = str(opp.rating) if opp and opp.rating > 0 else "—"

            self.history_table.setItem(row, 3, QTableWidgetItem(opp_name))

            item = QTableWidgetItem(opp_rtg)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.history_table.setItem(row, 4, item)

            # Sonuç (strictly matching MatchResult.white_score / black_score)
            res_str = "—"
            from models import MatchResult
            if match.is_bye:
                if match.result == MatchResult.HALF_POINT_BYE: res_str = "½ BYE"
                elif match.result == MatchResult.ZERO_POINT_BYE: res_str = "0 BYE"
                else: res_str = "1 BYE"
            else:
                if match.result == MatchResult.WHITE_WIN: res_str = "1 - 0" if is_white else "0 - 1"
                elif match.result == MatchResult.BLACK_WIN: res_str = "0 - 1" if is_white else "1 - 0"
                elif match.result == MatchResult.DRAW: res_str = "½ - ½"
                elif match.result == MatchResult.WHITE_FORFEIT: res_str = "- (f)" if is_white else "+ (f)"
                elif match.result == MatchResult.BLACK_FORFEIT: res_str = "+ (f)" if is_white else "- (f)"
                elif match.result == MatchResult.DOUBLE_FORFEIT: res_str = "- (f)"

            item = QTableWidgetItem(res_str)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            self.history_table.setItem(row, 5, item)

            # Live ΔR
            d_val = self._match_deltas.get((rnd_num, match.board))
            d_txt = f"{'+' if d_val > 0 else ''}{d_val:.1f}" if d_val is not None else "—"
            d_item = QTableWidgetItem(d_txt)
            d_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.history_table.setItem(row, 6, d_item)

        self.history_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for i in [0, 1, 2, 4, 5, 6]:
            self.history_table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)

class DashboardDialog(QDialog):
    """Startup dashboard to select or create tournaments from the SQLite database."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Elite Chess - Turnuva Yöneticisi")
        self.setWindowIcon(QIcon(resource_path("resources/logo.png")))
        self.resize(660, 440)
        self.selected_tournament_id = None
        self.open_file_requested = False
        self._init_ui()
        self._load_data()

    def _init_ui(self):
        from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QMessageBox
        layout = QVBoxLayout(self)

        # Header with Elite Chess logo
        from PyQt6.QtGui import QPixmap, QPainter, QPainterPath
        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        logo_lbl = QLabel()
        logo_lbl.setFixedSize(34, 34)
        pm = QPixmap(resource_path("resources/logo.png"))
        if not pm.isNull():
            scaled = pm.scaled(34, 34, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            rounded = QPixmap(34, 34)
            rounded.fill(Qt.GlobalColor.transparent)
            p = QPainter(rounded)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            clip = QPainterPath()
            clip.addRoundedRect(0, 0, 34, 34, 8, 8)
            p.setClipPath(clip)
            p.drawPixmap(0, 0, scaled)
            p.end()
            logo_lbl.setPixmap(rounded)
        header_row.addWidget(logo_lbl)

        header = QLabel("Kayıtlı Turnuvalar")
        font = header.font()
        font.setPointSize(14)
        font.setBold(True)
        header.setFont(font)
        header_row.addWidget(header, 1)
        layout.addLayout(header_row)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Turnuva Adı", "Tarih", "Son Değişiklik"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self._on_open)
        layout.addWidget(self.table)

        # Buttons (clean hierarchy & centered labels)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        self.btn_new = QPushButton("Yeni Turnuva")
        self.btn_new.setProperty("secondary", True)
        self.btn_new.clicked.connect(self._on_new)
        btn_layout.addWidget(self.btn_new)

        self.btn_open_file = QPushButton("Dosyadan Aç...")
        self.btn_open_file.setProperty("secondary", True)
        self.btn_open_file.clicked.connect(self._on_open_file)
        btn_layout.addWidget(self.btn_open_file)

        btn_layout.addStretch()

        self.btn_delete = QPushButton("Sil")
        self.btn_delete.setProperty("danger", True)
        self.btn_delete.clicked.connect(self._on_delete)
        btn_layout.addWidget(self.btn_delete)

        self.btn_open = QPushButton("Turnuvayı Aç")
        self.btn_open.setDefault(True)
        self.btn_open.clicked.connect(self._on_open)
        btn_layout.addWidget(self.btn_open)

        layout.addLayout(btn_layout)

    def _on_open_file(self):
        self.open_file_requested = True
        self.accept()

    def _load_data(self):
        from database import get_all_tournaments_info
        from PyQt6.QtWidgets import QTableWidgetItem
        from PyQt6.QtCore import Qt
        
        self.tournaments = get_all_tournaments_info()
        self.table.setRowCount(len(self.tournaments))
        for row, t in enumerate(self.tournaments):
            self.table.setItem(row, 0, QTableWidgetItem(t["name"]))
            self.table.setItem(row, 1, QTableWidgetItem(t["date"]))
            # Format datetime
            dt_str = t["last_modified"]
            try:
                dt_obj = datetime.fromisoformat(dt_str)
                display_dt = dt_obj.strftime("%Y-%m-%d %H:%M")
            except:
                display_dt = dt_str
            self.table.setItem(row, 2, QTableWidgetItem(display_dt))
            
            # Store ID in the first item
            self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, t["id"])

    def _on_new(self):
        self.selected_tournament_id = None
        self.accept()

    def _on_open(self):
        from PyQt6.QtWidgets import QMessageBox
        from PyQt6.QtCore import Qt
        
        row = self.table.currentRow()
        if row >= 0:
            item = self.table.item(row, 0)
            self.selected_tournament_id = item.data(Qt.ItemDataRole.UserRole)
            self.accept()
        else:
            QMessageBox.warning(self, "Uyarı", "Lütfen açmak için bir turnuva seçin.")

    def _on_delete(self):
        from PyQt6.QtWidgets import QMessageBox
        from PyQt6.QtCore import Qt
        from database import delete_tournament_from_db
        
        row = self.table.currentRow()
        if row < 0:
            return
            
        item = self.table.item(row, 0)
        t_id = item.data(Qt.ItemDataRole.UserRole)
        name = item.text()
        
        reply = QMessageBox.question(
            self, "Onay", 
            f"'{name}' turnuvasını silmek istediğinize emin misiniz?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            delete_tournament_from_db(t_id)
            self._load_data()


class UnpairedPlayersDialog(QDialog):
    """Dialog to show players who will not be paired in the upcoming round."""

    def __init__(self, unpaired_players: list[Player], missed_rounds_map: dict[str, list[str]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Eşlendirilmeyen Oyuncular")
        self.setMinimumWidth(450)
        self.setMinimumHeight(300)
        
        layout = QVBoxLayout(self)
        
        label = QLabel("Aşağıdaki oyuncular bu turda eşlendirilmeyecek.\nDevam etmek istiyor musunuz?")
        layout.addWidget(label)
        
        self.list_widget = QListWidget()
        for p in unpaired_players:
            past_missed = len(missed_rounds_map.get(p.id, []))
            
            if past_missed > 0:
                text = f"{p.full_name} (Geçmiş {past_missed} Tura Katılmadı)"
            else:
                text = p.full_name
                
            item = QListWidgetItem(text)
            
            if past_missed >= 2:
                item.setForeground(Qt.GlobalColor.red)
                font = item.font()
                font.setStrikeOut(True)
                item.setFont(font)
                
            self.list_widget.addItem(item)
            
        layout.addWidget(self.list_widget)
        
        btn_layout = QHBoxLayout()
        btn_yes = QPushButton("Evet, Eşlendir")
        btn_yes.clicked.connect(self.accept)
        btn_no = QPushButton("İptal")
        btn_no.clicked.connect(self.reject)
        
        btn_layout.addWidget(btn_yes)
        btn_layout.addWidget(btn_no)
        layout.addLayout(btn_layout)


class ManualPairingDialog(QDialog):
    """Arbiter tool to manually swap colors or exchange players across boards in a round,
    with real-time FIDE C1 rematch validation.
    """

    def __init__(self, tournament: Tournament, rnd, parent=None):
        super().__init__(parent)
        self.tournament = tournament
        self.rnd = rnd
        # Work on a shallow copy of Match objects so Cancel leaves round untouched
        from models import Match
        self.matches = [
            Match(board=m.board, white_id=m.white_id, black_id=m.black_id, result=m.result)
            for m in rnd.matches
        ]
        self.setWindowTitle(f"Manuel Eşlendirme Düzenleyici — Tur {rnd.round_number}")
        self.setMinimumSize(680, 480)
        self._init_ui()
        self._refresh_table()

    def _init_ui(self):
        layout = QVBoxLayout(self)

        info = QLabel(
            "Bir masada renk değiştirebilir veya iki farklı masadaki oyuncuları takas edebilirsiniz.\n"
            "FIDE C1 kuralına göre daha önce karşılaşmış oyuncular otomatik olarak kırmızı uyarıyla gösterilir."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Masa", "Beyaz", "Siyah", "FIDE Kontrol"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

        ctrl_layout = QHBoxLayout()
        btn_swap_color = QPushButton("Seçili Masada Renk Değiştir")
        btn_swap_color.clicked.connect(self._swap_selected_color)
        ctrl_layout.addWidget(btn_swap_color)

        btn_swap_whites = QPushButton("2 Masa Beyazlarını Takas Et")
        btn_swap_whites.clicked.connect(lambda: self._swap_between_boards("W", "W"))
        ctrl_layout.addWidget(btn_swap_whites)

        btn_swap_blacks = QPushButton("2 Masa Siyahlarını Takas Et")
        btn_swap_blacks.clicked.connect(lambda: self._swap_between_boards("B", "B"))
        ctrl_layout.addWidget(btn_swap_blacks)

        btn_swap_cross = QPushButton("Çapraz Takas (1.Beyaz ↔ 2.Siyah)")
        btn_swap_cross.clicked.connect(lambda: self._swap_between_boards("W", "B"))
        ctrl_layout.addWidget(btn_swap_cross)
        layout.addLayout(ctrl_layout)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _have_met_earlier(self, p1_id: str, p2_id: str) -> bool:
        if not p1_id or not p2_id or p1_id == "BYE" or p2_id == "BYE":
            return False
        for r in self.tournament.rounds:
            if r.round_number >= self.rnd.round_number:
                continue
            for m in r.matches:
                if (m.white_id == p1_id and m.black_id == p2_id) or (m.white_id == p2_id and m.black_id == p1_id):
                    if m.result.is_played or m.result.is_forfeit:
                        return True
        return False

    def _refresh_table(self):
        self.table.setRowCount(len(self.matches))
        for row, m in enumerate(self.matches):
            wp = self.tournament.get_player_by_id(m.white_id)
            bp = self.tournament.get_player_by_id(m.black_id) if m.black_id != "BYE" else None
            w_txt = f"{wp.full_name} ({wp.rating})" if wp else m.white_id
            b_txt = f"{bp.full_name} ({bp.rating})" if bp else "BYE"

            rematch = self._have_met_earlier(m.white_id, m.black_id)
            status = "⚠️ RÖVANŞ (C1 İhlali!)" if rematch else "✓ Uygun"

            self.table.setItem(row, 0, QTableWidgetItem(str(m.board)))
            self.table.setItem(row, 1, QTableWidgetItem(w_txt))
            self.table.setItem(row, 2, QTableWidgetItem(b_txt))
            st_item = QTableWidgetItem(status)
            if rematch:
                st_item.setForeground(Qt.GlobalColor.red)
            self.table.setItem(row, 3, st_item)

    def _selected_rows(self) -> list[int]:
        return sorted({idx.row() for idx in self.table.selectionModel().selectedRows()})

    def _swap_selected_color(self):
        rows = self._selected_rows()
        if not rows:
            return
        for r in rows:
            m = self.matches[r]
            if m.black_id != "BYE" and not m.is_bye:
                m.white_id, m.black_id = m.black_id, m.white_id
        self._refresh_table()

    def _swap_between_boards(self, side1: str, side2: str):
        rows = self._selected_rows()
        if len(rows) != 2:
            QMessageBox.information(self, "Bilgi", "Takas yapmak için Ctrl/Shift ile tam olarak 2 masa seçin.")
            return
        m1, m2 = self.matches[rows[0]], self.matches[rows[1]]
        if m1.black_id == "BYE" or m2.black_id == "BYE":
            QMessageBox.warning(self, "Uyarı", "BYE masalarıyla doğrudan takas yapılamaz.")
            return
        a = m1.white_id if side1 == "W" else m1.black_id
        b = m2.white_id if side2 == "W" else m2.black_id
        if side1 == "W":
            m1.white_id = b
        else:
            m1.black_id = b
        if side2 == "W":
            m2.white_id = a
        else:
            m2.black_id = a
        self._refresh_table()

    def get_matches(self):
        return self.matches


class CategoryPrizesDialog(QDialog):
    """View category standings and prize winners (Women, U10-U18, Rating bands)
    with optional 'no duplicate prize' rule and one-click PDF export.
    """

    def __init__(self, tournament: Tournament, parent=None):
        super().__init__(parent)
        self.tournament = tournament
        self.setWindowTitle("Kategori Sıralamaları & Ödül Dağıtımı")
        self.setMinimumSize(720, 520)
        self._init_ui()
        self._refresh()

    def _init_ui(self):
        layout = QVBoxLayout(self)

        top_row = QHBoxLayout()
        self.no_dup_check = QCheckBox("Çift Ödül Engelle (Bir sporcu yalnızca en yüksek tek ödülü alabilir)")
        self.no_dup_check.setChecked(True)
        self.no_dup_check.stateChanged.connect(self._refresh)
        top_row.addWidget(self.no_dup_check)
        top_row.addStretch()

        btn_pdf = QPushButton("Ödül Raporu PDF Kaydet")
        btn_pdf.clicked.connect(self._export_pdf)
        top_row.addWidget(btn_pdf)
        layout.addLayout(top_row)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["Kategori", "Derece", "Genel #", "Sporcu", "Rating", "D.Yılı", "Puan"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _refresh(self):
        from tournament_io import allocate_category_prizes
        blocks = allocate_category_prizes(
            self.tournament,
            no_duplicate_prizes=self.no_dup_check.isChecked(),
        )
        rows = []
        for blk in blocks:
            cat_name = blk["category"]["name"]
            for w in blk["winners"]:
                rows.append((cat_name, w))

        self.table.setRowCount(len(rows))
        for idx, (cat_name, w) in enumerate(rows):
            p = w["player"]
            self.table.setItem(idx, 0, QTableWidgetItem(cat_name))
            self.table.setItem(idx, 1, QTableWidgetItem(f"{w['cat_rank']}."))
            self.table.setItem(idx, 2, QTableWidgetItem(str(w["overall_rank"])))
            self.table.setItem(idx, 3, QTableWidgetItem(p.full_name))
            self.table.setItem(idx, 4, QTableWidgetItem(str(p.rating or "-")))
            self.table.setItem(idx, 5, QTableWidgetItem(str(p.birth_year or "-")))
            self.table.setItem(idx, 6, QTableWidgetItem(f"{w['score']:.1f}"))

    def _export_pdf(self):
        from tournament_io import export_pdf_report
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Ödül Raporu PDF Kaydet",
            f"{self.tournament.name}_Oduller.pdf",
            "PDF Dosyası (*.pdf)"
        )
        if filepath:
            if export_pdf_report(self.tournament, filepath, report_type="categories"):
                QMessageBox.information(self, "Başarılı", "Ödül raporu PDF olarak kaydedildi!")
            else:
                QMessageBox.critical(self, "Hata", "PDF oluşturulamadı!")
