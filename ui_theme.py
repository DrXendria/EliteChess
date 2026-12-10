"""
Application themes and styling.
4 themes: Light, Dark, Modern Dark, System.
"""
import sys
from enum import Enum


class AppTheme(Enum):
    LIGHT = "light"
    DARK = "dark"
    MODERN_DARK = "modern_dark"
    SYSTEM = "system"

    @property
    def display_name(self) -> str:
        names = {
            AppTheme.LIGHT: "Açık (Light)",
            AppTheme.DARK: "Koyu (Dark)",
            AppTheme.MODERN_DARK: "Modern Koyu",
            AppTheme.SYSTEM: "Sistem",
        }
        return names[self]


def detect_system_theme() -> str:
    """Detect OS theme preference across Windows, Linux (GNOME/KDE/Qt 6.5+), and macOS."""
    # 1. Qt 6.5+ native cross-platform ColorScheme detection
    try:
        from PyQt6.QtGui import QGuiApplication
        from PyQt6.QtCore import Qt
        app = QGuiApplication.instance()
        if app is not None and hasattr(app.styleHints(), "colorScheme"):
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"
    except Exception:
        pass

    # 2. Windows Registry fallback
    try:
        if sys.platform == 'win32':
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            )
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)
            return "light" if value == 1 else "dark"
    except Exception:
        pass

    # 3. Linux desktop environment fallback (GNOME gsettings / GTK_THEME)
    if sys.platform.startswith("linux"):
        try:
            import os, subprocess
            gtk_theme = os.environ.get("GTK_THEME", "").lower()
            if "dark" in gtk_theme:
                return "dark"
            out = subprocess.run(
                ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                capture_output=True, text=True, timeout=1.5
            )
            if out.returncode == 0 and "dark" in out.stdout.lower():
                return "dark"
        except Exception:
            pass

    return "light"


def get_stylesheet(theme: AppTheme) -> str:
    """Get QSS stylesheet for the given theme."""
    if theme == AppTheme.SYSTEM:
        detected = detect_system_theme()
        if detected == "dark":
            return _dark_stylesheet()
        return _light_stylesheet()
    elif theme == AppTheme.LIGHT:
        return _light_stylesheet()
    elif theme == AppTheme.DARK:
        return _dark_stylesheet()
    elif theme == AppTheme.MODERN_DARK:
        return _modern_dark_stylesheet()
    return ""


def _platform_font_family() -> str:
    """Return a clean, crisp native UI font name that Qt6 QSS resolves accurately."""
    if sys.platform == "win32":
        return "'Segoe UI'"
    if sys.platform == "darwin":
        return "'.AppleSystemUIFont', 'Helvetica Neue'"
    return "'Noto Sans', 'Cantarell', 'Ubuntu', 'DejaVu Sans'"


# ─── LIGHT (Minimal Stone / Alabaster Monochrome) ────────────────────────────

def _light_stylesheet() -> str:
    font_fam = _platform_font_family()
    return f"""
    QWidget {{
        font-family: {font_fam};
        font-size: 13px;
        font-weight: 400;
    }}
    QMainWindow, QDialog {{
        background-color: #f4f5f6;
        color: #141517;
    }}
    QCheckBox {{
        color: #18191c;
        font-weight: 400;
        spacing: 6px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    /* Sidebar & Shell */
    QFrame#Sidebar {{
        background-color: #ffffff;
        border-right: 1px solid #e4e6ea;
    }}
    QFrame#TopBar {{
        background-color: #ffffff;
        border-bottom: 1px solid #e4e6ea;
    }}
    QFrame[card="true"] {{
        background-color: #ffffff;
        border: 1px solid #e4e6ea;
        border-radius: 12px;
    }}
    QFrame[kpi="true"] {{
        background-color: #ffffff;
        border: 1px solid #e4e6ea;
        border-radius: 12px;
    }}
    QPushButton[nav="true"] {{
        background-color: transparent;
        color: #3f4550;
        border: none;
        border-radius: 8px;
        padding: 9px 12px;
        text-align: left;
        font-weight: 500;
        min-width: 0px;
    }}
    QPushButton[nav="true"]:hover {{
        background-color: #f0f2f5;
        color: #111316;
    }}
    QPushButton[nav="true"][active="true"] {{
        background-color: #e6e8ee;
        color: #111316;
        font-weight: 600;
    }}
    QPushButton[iconbtn="true"] {{
        background-color: transparent;
        color: #18191c;
        border: 1px solid #dfe2e8;
        border-radius: 7px;
        padding: 0px;
        min-width: 0px;
        font-size: 15px;
        font-weight: 600;
    }}
    QPushButton[iconbtn="true"]:hover {{
        background-color: #eff1f4;
        border-color: #c8cdd6;
    }}
    QPushButton[ghost="true"] {{
        background-color: transparent;
        color: #3a3d45;
        border: 1px solid #e2e4e9;
        border-radius: 7px;
        padding: 6px 12px;
        font-weight: 500;
        min-width: 0px;
    }}
    QPushButton[ghost="true"]:hover {{
        background-color: #f1f2f5;
        border-color: #cfd3db;
        color: #141517;
    }}
    QLabel[muted="true"] {{
        color: #646974;
        font-size: 12px;
    }}
    QLabel[pill="true"] {{
        background-color: #f1f2f5;
        color: #2c2f36;
        border: 1px solid #e2e4e9;
        border-radius: 6px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 500;
    }}
    QProgressBar {{
        background-color: #e9ebef;
        border: none;
        border-radius: 3px;
        max-height: 6px;
    }}
    QProgressBar::chunk {{
        background-color: #18191c;
        border-radius: 3px;
    }}
    QMenuBar {{
        background-color: #fafafa;
        border-bottom: 1px solid #e4e6ea;
        padding: 2px;
    }}
    QMenuBar::item {{
        padding: 5px 11px;
        background: transparent;
        color: #272a30;
    }}
    QMenuBar::item:selected {{
        background-color: #eceef2;
        border-radius: 5px;
    }}
    QMenu {{
        background-color: #ffffff;
        border: 1px solid #dfe1e6;
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 24px;
        color: #18191c;
    }}
    QMenu::item:selected {{
        background-color: #f1f2f5;
        color: #111214;
        border-radius: 5px;
    }}
    QTabWidget::pane {{
        border: none;
        background: transparent;
    }}
    QTabBar::tab {{
        background: transparent;
        color: #646974;
        padding: 8px 18px;
        margin-right: 4px;
        border-bottom: 2px solid transparent;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        color: #141517;
        border-bottom: 2px solid #18191c;
        font-weight: 600;
    }}
    QTabBar::tab:hover {{
        color: #141517;
    }}
    QTableWidget, QTableView {{
        background-color: #ffffff;
        color: #18191c;
        alternate-background-color: #fafafb;
        gridline-color: #edeef1;
        border: 1px solid #e4e6ea;
        border-radius: 10px;
        selection-background-color: #e9ecf1;
        selection-color: #111214;
    }}
    QHeaderView::section {{
        background-color: #f5f6f8;
        color: #4b505a;
        padding: 8px 10px;
        border: none;
        border-bottom: 1px solid #e4e6ea;
        font-weight: 600;
        font-size: 12px;
    }}
    QPushButton {{
        background-color: #18191c;
        color: #ffffff;
        border: 1px solid #18191c;
        padding: 7px 14px;
        border-radius: 7px;
        font-weight: 500;
        min-width: 72px;
    }}
    QPushButton:hover {{
        background-color: #2d3036;
        border-color: #2d3036;
    }}
    QPushButton:pressed {{
        background-color: #0e0f11;
    }}
    QPushButton:disabled {{
        background-color: #d8dbe0;
        border-color: #d8dbe0;
        color: #8b909a;
    }}
    QPushButton[secondary="true"] {{
        background-color: #ffffff;
        color: #272a30;
        border: 1px solid #d8dbe2;
    }}
    QPushButton[secondary="true"]:hover {{
        background-color: #f1f2f5;
        border-color: #c5c9d2;
    }}
    QPushButton[danger="true"] {{
        background-color: #ffffff;
        color: #c62828;
        border: 1px solid #f0c2c2;
    }}
    QPushButton[danger="true"]:hover {{
        background-color: #c62828;
        color: #ffffff;
        border-color: #c62828;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        padding: 6px 10px;
        border: 1px solid #d8dbe2;
        border-radius: 7px;
        background: #ffffff;
        color: #18191c;
        font-weight: 400;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 1.5px solid #18191c;
    }}
    QComboBox::drop-down {{
        border: none;
        padding-right: 8px;
    }}
    QComboBox QAbstractItemView, QListWidget {{
        background: #ffffff;
        color: #18191c;
        border: 1px solid #d8dbe2;
        border-radius: 8px;
        selection-background-color: #eceef2;
        selection-color: #111214;
        font-weight: 400;
    }}
    QGroupBox {{
        font-weight: 400;
        border: 1px solid #e4e6ea;
        border-radius: 10px;
        margin-top: 12px;
        padding-top: 14px;
        background: #ffffff;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: #272a30;
        font-weight: 600;
    }}
    QStatusBar {{
        background: #fafafa;
        border-top: 1px solid #e4e6ea;
        color: #646974;
        font-size: 12px;
    }}
    QToolBar {{
        background: #ffffff;
        border-bottom: 1px solid #e4e6ea;
        spacing: 6px;
        padding: 6px 10px;
    }}
    QLabel {{
        color: #18191c;
        font-weight: 400;
    }}
    QScrollBar:vertical {{
        width: 7px;
        background: transparent;
    }}
    QScrollBar::handle:vertical {{
        background: #cfd3db;
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #aeb4bf;
    }}
    """


# ─── DARK (Minimal Granite Monochrome) ───────────────────────────────────────

def _dark_stylesheet() -> str:
    font_fam = _platform_font_family()
    return f"""
    QWidget {{
        font-family: {font_fam};
        font-size: 13px;
        font-weight: 400;
    }}
    QMainWindow, QDialog {{
        background-color: #0d0e10;
        color: #eceef2;
    }}
    QCheckBox {{
        color: #e4e6eb;
        font-weight: 400;
        spacing: 6px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    /* Sidebar & Shell */
    QFrame#Sidebar {{
        background-color: #111316;
        border-right: 1px solid #22252b;
    }}
    QFrame#TopBar {{
        background-color: #111316;
        border-bottom: 1px solid #22252b;
    }}
    QFrame[card="true"] {{
        background-color: #15171b;
        border: 1px solid #23262d;
        border-radius: 12px;
    }}
    QFrame[kpi="true"] {{
        background-color: #15171b;
        border: 1px solid #23262d;
        border-radius: 12px;
    }}
    QPushButton[nav="true"] {{
        background-color: transparent;
        color: #c8cdd6;
        border: none;
        border-radius: 8px;
        padding: 9px 12px;
        text-align: left;
        font-weight: 500;
        min-width: 0px;
    }}
    QPushButton[nav="true"]:hover {{
        background-color: #1c1f25;
        color: #ffffff;
    }}
    QPushButton[nav="true"][active="true"] {{
        background-color: #242830;
        color: #ffffff;
        font-weight: 600;
    }}
    QPushButton[iconbtn="true"] {{
        background-color: #181a1f;
        color: #f3f4f6;
        border: 1px solid #2b2f38;
        border-radius: 7px;
        padding: 0px;
        min-width: 0px;
        font-size: 15px;
        font-weight: 600;
    }}
    QPushButton[iconbtn="true"]:hover {{
        background-color: #242830;
        border-color: #3d4350;
        color: #ffffff;
    }}
    QPushButton[ghost="true"] {{
        background-color: #181a1f;
        color: #d8dce3;
        border: 1px solid #272b33;
        border-radius: 7px;
        padding: 6px 12px;
        font-weight: 500;
        min-width: 0px;
    }}
    QPushButton[ghost="true"]:hover {{
        background-color: #22262e;
        border-color: #363c47;
        color: #ffffff;
    }}
    QLabel[muted="true"] {{
        color: #888e9b;
        font-size: 12px;
    }}
    QLabel[pill="true"] {{
        background-color: #1d2026;
        color: #d8dce3;
        border: 1px solid #2a2e37;
        border-radius: 6px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 500;
    }}
    QProgressBar {{
        background-color: #22252c;
        border: none;
        border-radius: 3px;
        max-height: 6px;
    }}
    QProgressBar::chunk {{
        background-color: #e5e7eb;
        border-radius: 3px;
    }}
    QMenuBar {{
        background-color: #111316;
        border-bottom: 1px solid #22252b;
        padding: 2px;
    }}
    QMenuBar::item {{
        padding: 5px 11px;
        background: transparent;
        color: #cfd4dd;
    }}
    QMenuBar::item:selected {{
        background-color: #20232a;
        color: #ffffff;
        border-radius: 5px;
    }}
    QMenu {{
        background-color: #16181d;
        border: 1px solid #292d36;
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 24px;
        color: #e4e6eb;
    }}
    QMenu::item:selected {{
        background-color: #252932;
        color: #ffffff;
        border-radius: 5px;
    }}
    QTabWidget::pane {{
        border: none;
        background: transparent;
    }}
    QTabBar::tab {{
        background: transparent;
        color: #888e9b;
        padding: 8px 18px;
        margin-right: 4px;
        border-bottom: 2px solid transparent;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        color: #ffffff;
        border-bottom: 2px solid #f3f4f6;
        font-weight: 600;
    }}
    QTabBar::tab:hover {{
        color: #e4e6eb;
    }}
    QTableWidget, QTableView {{
        background-color: #14161a;
        alternate-background-color: #181a1f;
        gridline-color: #21242b;
        border: 1px solid #23262d;
        border-radius: 10px;
        color: #eceef2;
        selection-background-color: #282c36;
        selection-color: #ffffff;
    }}
    QHeaderView::section {{
        background-color: #1a1d23;
        color: #9ba1ae;
        padding: 8px 10px;
        border: none;
        border-bottom: 1px solid #252932;
        font-weight: 600;
        font-size: 12px;
    }}
    QPushButton {{
        background-color: #f3f4f6;
        color: #0d0e10;
        border: 1px solid #f3f4f6;
        padding: 7px 14px;
        border-radius: 7px;
        font-weight: 600;
        min-width: 72px;
    }}
    QPushButton:hover {{
        background-color: #ffffff;
        border-color: #ffffff;
    }}
    QPushButton:pressed {{
        background-color: #d5d8df;
    }}
    QPushButton:disabled {{
        background-color: #22252c;
        border-color: #262930;
        color: #5b616e;
    }}
    QPushButton[secondary="true"] {{
        background-color: #1c1f25;
        color: #e4e6eb;
        border: 1px solid #2c303a;
        font-weight: 500;
    }}
    QPushButton[secondary="true"]:hover {{
        background-color: #252932;
        border-color: #3a404d;
        color: #ffffff;
    }}
    QPushButton[danger="true"] {{
        background-color: #1d1517;
        color: #f87171;
        border: 1px solid #4a2326;
        font-weight: 500;
    }}
    QPushButton[danger="true"]:hover {{
        background-color: #c83232;
        color: #ffffff;
        border-color: #c83232;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        padding: 6px 10px;
        border: 1px solid #292d36;
        border-radius: 7px;
        background: #181a1f;
        color: #eceef2;
        font-weight: 400;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 1.5px solid #9ca3af;
    }}
    QComboBox::drop-down {{
        border: none;
        padding-right: 8px;
    }}
    QComboBox QAbstractItemView, QListWidget {{
        background: #181a1f;
        color: #eceef2;
        border: 1px solid #2b2f38;
        border-radius: 8px;
        selection-background-color: #282c36;
        selection-color: #ffffff;
        font-weight: 400;
    }}
    QGroupBox {{
        font-weight: 400;
        border: 1px solid #23262d;
        border-radius: 10px;
        margin-top: 12px;
        padding-top: 14px;
        background: #14161a;
        color: #eceef2;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: #cfd4dd;
        font-weight: 600;
    }}
    QStatusBar {{
        background: #111316;
        border-top: 1px solid #22252b;
        color: #888e9b;
        font-size: 12px;
    }}
    QToolBar {{
        background: #111316;
        border-bottom: 1px solid #22252b;
        spacing: 6px;
        padding: 6px 10px;
    }}
    QLabel {{
        color: #e4e6eb;
        font-weight: 400;
    }}
    QScrollBar:vertical {{
        width: 7px;
        background: transparent;
    }}
    QScrollBar::handle:vertical {{
        background: #30343e;
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #464c5a;
    }}
    """


# ─── MODERN DARK (Smoked Granite Glass) ──────────────────────────────────────

def _modern_dark_stylesheet() -> str:
    font_fam = _platform_font_family()
    return f"""
    QWidget {{
        font-family: {font_fam};
        font-size: 13px;
        font-weight: 400;
    }}
    QMainWindow, QDialog {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 #08090b, stop:0.5 #101216, stop:1 #0b0d10);
        color: #f3f4f6;
    }}
    QCheckBox {{
        color: #e5e7eb;
        font-weight: 400;
        spacing: 6px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QFrame#Sidebar {{
        background-color: rgba(15, 17, 21, 225);
        border-right: 1px solid rgba(255, 255, 255, 0.08);
    }}
    QFrame#TopBar {{
        background-color: rgba(15, 17, 21, 225);
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }}
    QFrame[card="true"], QFrame[kpi="true"] {{
        background-color: rgba(255, 255, 255, 0.035);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 14px;
    }}
    QPushButton[nav="true"] {{
        background-color: transparent;
        color: #d1d5db;
        border: none;
        border-radius: 8px;
        padding: 9px 12px;
        text-align: left;
        font-weight: 500;
        min-width: 0px;
    }}
    QPushButton[nav="true"]:hover {{
        background-color: rgba(255, 255, 255, 0.06);
        color: #ffffff;
    }}
    QPushButton[nav="true"][active="true"] {{
        background-color: rgba(255, 255, 255, 0.12);
        color: #ffffff;
        font-weight: 600;
    }}
    QPushButton[iconbtn="true"] {{
        background-color: rgba(255, 255, 255, 0.05);
        color: #f3f4f6;
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 7px;
        padding: 0px;
        min-width: 0px;
        font-size: 15px;
        font-weight: 600;
    }}
    QPushButton[iconbtn="true"]:hover {{
        background-color: rgba(255, 255, 255, 0.10);
        border-color: rgba(255, 255, 255, 0.22);
        color: #ffffff;
    }}
    QPushButton[ghost="true"] {{
        background-color: rgba(255, 255, 255, 0.04);
        color: #e5e7eb;
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 8px;
        padding: 6px 12px;
        font-weight: 500;
        min-width: 0px;
    }}
    QPushButton[ghost="true"]:hover {{
        background-color: rgba(255, 255, 255, 0.09);
        border-color: rgba(255, 255, 255, 0.20);
        color: #ffffff;
    }}
    QLabel[muted="true"] {{
        color: #9ca3af;
        font-size: 12px;
    }}
    QLabel[pill="true"] {{
        background-color: rgba(255, 255, 255, 0.06);
        color: #e5e7eb;
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 6px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 500;
    }}
    QProgressBar {{
        background-color: rgba(255, 255, 255, 0.08);
        border: none;
        border-radius: 3px;
        max-height: 6px;
    }}
    QProgressBar::chunk {{
        background-color: #f3f4f6;
        border-radius: 3px;
    }}
    QMenuBar {{
        background-color: rgba(12, 14, 17, 230);
        border-bottom: 1px solid rgba(255, 255, 255, 0.07);
        padding: 2px;
    }}
    QMenuBar::item {{
        padding: 5px 11px;
        background: transparent;
        color: #d1d5db;
    }}
    QMenuBar::item:selected {{
        background-color: rgba(255, 255, 255, 0.08);
        color: #ffffff;
        border-radius: 5px;
    }}
    QMenu {{
        background-color: rgba(18, 20, 25, 248);
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 9px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 24px;
        color: #e5e7eb;
    }}
    QMenu::item:selected {{
        background-color: rgba(255, 255, 255, 0.10);
        color: #ffffff;
        border-radius: 5px;
    }}
    QTabWidget::pane {{
        border: none;
        background: transparent;
    }}
    QTabBar::tab {{
        background: transparent;
        color: #9ca3af;
        padding: 8px 18px;
        margin-right: 4px;
        border-bottom: 2px solid transparent;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        color: #ffffff;
        border-bottom: 2px solid #f3f4f6;
        font-weight: 600;
    }}
    QTableWidget, QTableView {{
        background-color: rgba(255, 255, 255, 0.03);
        alternate-background-color: rgba(255, 255, 255, 0.018);
        gridline-color: rgba(255, 255, 255, 0.06);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 10px;
        color: #f3f4f6;
        selection-background-color: rgba(255, 255, 255, 0.12);
        selection-color: #ffffff;
    }}
    QHeaderView::section {{
        background-color: rgba(255, 255, 255, 0.05);
        color: #9ca3af;
        padding: 8px 10px;
        border: none;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        font-weight: 600;
        font-size: 12px;
    }}
    QPushButton {{
        background-color: #f3f4f6;
        color: #090a0c;
        border: 1px solid #f3f4f6;
        padding: 7px 14px;
        border-radius: 8px;
        font-weight: 600;
        min-width: 72px;
    }}
    QPushButton:hover {{
        background-color: #ffffff;
    }}
    QPushButton:pressed {{
        background-color: #d1d5db;
    }}
    QPushButton:disabled {{
        background-color: rgba(255, 255, 255, 0.06);
        border-color: rgba(255, 255, 255, 0.06);
        color: #6b7280;
    }}
    QPushButton[secondary="true"] {{
        background: rgba(255, 255, 255, 0.05);
        color: #e5e7eb;
        border: 1px solid rgba(255, 255, 255, 0.11);
        font-weight: 500;
    }}
    QPushButton[secondary="true"]:hover {{
        background: rgba(255, 255, 255, 0.10);
        border-color: rgba(255, 255, 255, 0.20);
    }}
    QPushButton[danger="true"] {{
        background-color: rgba(239, 68, 68, 0.12);
        color: #f87171;
        border: 1px solid rgba(239, 68, 68, 0.30);
        font-weight: 500;
    }}
    QPushButton[danger="true"]:hover {{
        background-color: #dc2626;
        color: #ffffff;
        border-color: #dc2626;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        padding: 6px 10px;
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 8px;
        background: rgba(12, 14, 18, 200);
        color: #f3f4f6;
        font-weight: 400;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 1.5px solid rgba(255, 255, 255, 0.45);
    }}
    QComboBox::drop-down {{
        border: none;
        padding-right: 8px;
    }}
    QComboBox QAbstractItemView, QListWidget {{
        background: rgba(16, 18, 23, 248);
        color: #f3f4f6;
        border: 1px solid rgba(255, 255, 255, 0.12);
        selection-background-color: rgba(255, 255, 255, 0.12);
        selection-color: #ffffff;
        border-radius: 8px;
        font-weight: 400;
    }}
    QGroupBox {{
        font-weight: 400;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        margin-top: 12px;
        padding-top: 14px;
        background: rgba(255, 255, 255, 0.03);
        color: #f3f4f6;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: #d1d5db;
        font-weight: 600;
    }}
    QStatusBar {{
        background: rgba(12, 14, 17, 230);
        border-top: 1px solid rgba(255, 255, 255, 0.07);
        color: #9ca3af;
        font-size: 12px;
    }}
    QToolBar {{
        background: rgba(12, 14, 17, 230);
        border-bottom: 1px solid rgba(255, 255, 255, 0.07);
        spacing: 6px;
        padding: 6px 10px;
    }}
    QLabel {{
        color: #e5e7eb;
        font-weight: 400;
    }}
    QScrollBar:vertical {{
        width: 7px;
        background: transparent;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(255, 255, 255, 0.18);
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(255, 255, 255, 0.32);
    }}
    """
