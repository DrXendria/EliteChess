"""
Lightweight desktop localization (Turkish / English) for Elite Chess Tournament Manager.
Zero external dependencies; persists preference via QSettings when Qt is active.
"""

_CURRENT_LANG = "tr"

TRANSLATIONS: dict[str, dict[str, str]] = {
    "tr": {
        "app_title": "Elite Chess Tournament Manager",
        "menu_file": "Dosya",
        "menu_edit": "Düzenle",
        "menu_pair": "Eşleştirme",
        "menu_rounds": "Turlar",
        "menu_view": "Görünüm",
        "menu_theme": "Tema",
        "menu_language": "Dil (Language)",
        "menu_help": "Yardım",
        "menu_pdf": "PDF Raporu Dışa Aktar",
        "act_dashboard": "Turnuva Panosu (Dashboard)...",
        "act_new": "Yeni Turnuva...",
        "act_open": "Turnuva Aç (.swt)...",
        "act_save": "Kaydet",
        "act_save_as": "Farklı Kaydet...",
        "act_html": "HTML Dışa Aktar...",
        "act_excel": "Excel Dışa Aktar...",
        "act_trf": "FIDE Turnuva Raporu (.trf)...",
        "act_pdf_standings": "Sıralama Listesi (.pdf)...",
        "act_pdf_pairings": "Aktif Tur Eşlendirme Listesi (.pdf)...",
        "act_pdf_start": "Başlangıç Sıralaması (.pdf)...",
        "act_pdf_slips": "Masa Sonuç Fişleri (.pdf)...",
        "act_pdf_cats": "Kategori & Ödül Raporu (.pdf)...",
        "act_categories": "Kategori Sıralamaları & Ödüller...",
        "act_exit": "Çıkış",
        "act_settings": "Turnuva Ayarları...",
        "act_add_player": "Oyuncu Ekle...",
        "act_fide_import": "FIDE Listesinden Ekle...",
        "act_list_import": "Listeden İçe Aktar...",
        "act_add_team": "Takım Ekle...",
        "act_auto_pair": "Otomatik Eşleştir",
        "act_delete_round": "Turu Sil",
        "act_complete_round": "Turu Tamamla",
        "act_check_updates": "Güncellemeleri Kontrol Et...",
        "act_about": "Hakkında...",
        "tab_tournament": "Turnuva",
        "tab_players": "Oyuncular",
        "tab_rounds": "Turlar",
        "tab_standings": "Sıralama",
        "tab_crosstable": "Çapraz Tablo",
        "tab_broadcast": "Canlı Yayın",
        "team_standings_title": "Takım Sıralaması (FIDE C.04.4 — Maç Puanı 2-1-0)",
        "col_rank": "#",
        "col_team": "Takım",
        "col_mp": "Maç Puanı",
        "col_gp": "Masa Puanı",
        "col_tbh": "Takım Buchholz",
        "col_members": "Oyuncu Sayısı",
        "btn_pair": " Eşleştir",
        "btn_complete": " Turu Tamamla",
        "btn_manual": " Manuel Düzenle",
        "btn_slips": " Sonuç Fişleri (PDF)",
        "btn_delete_round": " Turu Sil",
        "btn_refresh": " Yenile",
        "lang_changed_msg": "Uygulama dili Türkçe olarak değiştirildi.",
    },
    "en": {
        "app_title": "Elite Chess Tournament Manager",
        "menu_file": "File",
        "menu_edit": "Edit",
        "menu_pair": "Pairings",
        "menu_rounds": "Rounds",
        "menu_view": "View",
        "menu_theme": "Theme",
        "menu_language": "Language (Dil)",
        "menu_help": "Help",
        "menu_pdf": "Export PDF Report",
        "act_dashboard": "Tournament Dashboard...",
        "act_new": "New Tournament...",
        "act_open": "Open Tournament (.swt)...",
        "act_save": "Save",
        "act_save_as": "Save As...",
        "act_html": "Export HTML...",
        "act_excel": "Export Excel...",
        "act_trf": "FIDE Tournament Report (.trf)...",
        "act_pdf_standings": "Standings (.pdf)...",
        "act_pdf_pairings": "Current Round Pairings (.pdf)...",
        "act_pdf_start": "Starting Rank List (.pdf)...",
        "act_pdf_slips": "Board Result Slips (.pdf)...",
        "act_pdf_cats": "Categories & Prizes (.pdf)...",
        "act_categories": "Category Standings & Prizes...",
        "act_exit": "Exit",
        "act_settings": "Tournament Settings...",
        "act_add_player": "Add Player...",
        "act_fide_import": "Import from FIDE XML...",
        "act_list_import": "Import Player List...",
        "act_add_team": "Add Team...",
        "act_auto_pair": "Generate Pairings",
        "act_delete_round": "Delete Round",
        "act_complete_round": "Complete Round",
        "act_check_updates": "Check for Updates...",
        "act_about": "About...",
        "tab_tournament": "Tournament",
        "tab_players": "Players",
        "tab_rounds": "Rounds",
        "tab_standings": "Standings",
        "tab_crosstable": "Cross Table",
        "tab_broadcast": "Live Broadcast",
        "team_standings_title": "Team Standings (FIDE C.04.4 — Match Points 2-1-0)",
        "col_rank": "#",
        "col_team": "Team",
        "col_mp": "Match Pts",
        "col_gp": "Game Pts",
        "col_tbh": "Team Buchholz",
        "col_members": "Players",
        "btn_pair": " Pair Round",
        "btn_complete": " Complete Round",
        "btn_manual": " Manual Editor",
        "btn_slips": " Result Slips (PDF)",
        "btn_delete_round": " Delete Round",
        "btn_refresh": " Refresh",
        "lang_changed_msg": "Application language switched to English.",
    },
}


def get_lang() -> str:
    return _CURRENT_LANG


def set_lang(lang: str) -> str:
    global _CURRENT_LANG
    code = (lang or "tr").lower()
    if code not in TRANSLATIONS:
        code = "tr"
    _CURRENT_LANG = code
    try:
        from PyQt6.QtCore import QSettings
        QSettings("EliteChess", "Settings").setValue("language", code)
    except Exception:
        pass
    return _CURRENT_LANG


def load_saved_lang() -> str:
    global _CURRENT_LANG
    try:
        from PyQt6.QtCore import QSettings
        saved = QSettings("EliteChess", "Settings").value("language", "tr")
        if saved in TRANSLATIONS:
            _CURRENT_LANG = saved
    except Exception:
        pass
    return _CURRENT_LANG


def tr(key: str) -> str:
    table = TRANSLATIONS.get(_CURRENT_LANG, TRANSLATIONS["tr"])
    return table.get(key, TRANSLATIONS["tr"].get(key, key))
