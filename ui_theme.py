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


# ─── LIGHT (Warm Ivory & Bronze-Gold) ────────────────────────────────────────

def _light_stylesheet() -> str:
    font_fam = _platform_font_family()
    return f"""
    QWidget {{
        font-family: {font_fam};
        font-size: 13px;
        font-weight: 400;
    }}
    QMainWindow, QDialog {{
        background-color: #f4f2ed;
        color: #1c1917;
    }}
    QCheckBox {{
        color: #1c1917;
        font-weight: 400;
        spacing: 6px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QMenuBar {{
        background-color: #fbfaf7;
        border-bottom: 1px solid #e4e0d8;
        padding: 2px;
    }}
    QMenuBar::item {{
        padding: 6px 12px;
        background: transparent;
        color: #292524;
    }}
    QMenuBar::item:selected {{
        background-color: #ece8df;
        border-radius: 5px;
    }}
    QMenu {{
        background-color: #ffffff;
        border: 1px solid #dfd9ce;
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 24px;
        color: #1c1917;
    }}
    QMenu::item:selected {{
        background-color: #f4ebd8;
        color: #7c5615;
        border-radius: 5px;
    }}
    QTabWidget::pane {{
        border: 1px solid #e4e0d8;
        background: #ffffff;
        border-radius: 10px;
    }}
    QTabBar::tab {{
        background: #eae6dd;
        color: #57534e;
        padding: 8px 20px;
        margin-right: 3px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        background: #ffffff;
        color: #8f641c;
        border-bottom: 2px solid #b58129;
    }}
    QTabBar::tab:hover {{
        background: #f2efe9;
    }}
    QTableWidget, QTableView {{
        background-color: #ffffff;
        color: #1c1917;
        alternate-background-color: #faf9f6;
        gridline-color: #edeae3;
        border: 1px solid #e4e0d8;
        border-radius: 8px;
        selection-background-color: #f4ebd8;
        selection-color: #1c1917;
    }}
    QHeaderView::section {{
        background-color: #262932;
        color: #f5f5f4;
        padding: 7px 10px;
        border: none;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: #b58129;
        color: #ffffff;
        border: none;
        padding: 7px 16px;
        border-radius: 7px;
        font-weight: 500;
        min-width: 80px;
    }}
    QPushButton:hover {{
        background-color: #9e6f20;
    }}
    QPushButton:pressed {{
        background-color: #855c19;
    }}
    QPushButton:disabled {{
        background-color: #c8c2b8;
        color: #f5f5f4;
    }}
    QPushButton[secondary="true"] {{
        background-color: #ece8df;
        color: #292524;
    }}
    QPushButton[secondary="true"]:hover {{
        background-color: #e0dad0;
    }}
    QPushButton[danger="true"] {{
        background-color: #c83232;
        color: #ffffff;
    }}
    QPushButton[danger="true"]:hover {{
        background-color: #a82626;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        padding: 6px 10px;
        border: 1px solid #dcd6ca;
        border-radius: 7px;
        background: #ffffff;
        color: #1c1917;
        font-weight: 400;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 2px solid #b58129;
    }}
    QComboBox::drop-down {{
        border: none;
        padding-right: 8px;
    }}
    QComboBox QAbstractItemView, QListWidget {{
        background: #ffffff;
        color: #1c1917;
        border: 1px solid #dcd6ca;
        border-radius: 7px;
        selection-background-color: #f4ebd8;
        selection-color: #1c1917;
        font-weight: 400;
    }}
    QGroupBox {{
        font-weight: 400;
        border: 1px solid #e4e0d8;
        border-radius: 10px;
        margin-top: 12px;
        padding-top: 14px;
        background: #ffffff;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: #8f641c;
        font-weight: 600;
    }}
    QStatusBar {{
        background: #fbfaf7;
        border-top: 1px solid #e4e0d8;
        color: #6b655e;
    }}
    QToolBar {{
        background: #fbfaf7;
        border-bottom: 1px solid #e4e0d8;
        spacing: 4px;
        padding: 4px;
    }}
    QLabel {{
        color: #1c1917;
        font-weight: 400;
    }}
    QScrollBar:vertical {{
        width: 8px;
        background: #f4f2ed;
    }}
    QScrollBar::handle:vertical {{
        background: #c5bfb4;
        border-radius: 4px;
        min-height: 20px;
    }}
    """


# ─── DARK (Obsidian Graphite & Champagne Gold) ───────────────────────────────

def _dark_stylesheet() -> str:
    font_fam = _platform_font_family()
    return f"""
    QWidget {{
        font-family: {font_fam};
        font-size: 13px;
        font-weight: 400;
    }}
    QMainWindow, QDialog {{
        background-color: #111318;
        color: #eceff4;
    }}
    QCheckBox {{
        color: #e5e9f0;
        font-weight: 400;
        spacing: 6px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QMenuBar {{
        background-color: #161920;
        border-bottom: 1px solid #252932;
        padding: 2px;
    }}
    QMenuBar::item {{
        padding: 6px 12px;
        background: transparent;
        color: #e2e6ee;
    }}
    QMenuBar::item:selected {{
        background-color: #252a35;
        border-radius: 5px;
    }}
    QMenu {{
        background-color: #181c24;
        border: 1px solid #2a303d;
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 24px;
        color: #e2e6ee;
    }}
    QMenu::item:selected {{
        background-color: #2c261a;
        color: #e5be6e;
        border-radius: 5px;
    }}
    QTabWidget::pane {{
        border: 1px solid #242832;
        background: #161920;
        border-radius: 10px;
    }}
    QTabBar::tab {{
        background: #111318;
        color: #8f98a8;
        padding: 8px 20px;
        margin-right: 3px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        background: #161920;
        color: #e5be6e;
        border-bottom: 2px solid #d4a853;
    }}
    QTabBar::tab:hover {{
        background: #1c2029;
        color: #eceff4;
    }}
    QTableWidget, QTableView {{
        background-color: #161920;
        alternate-background-color: #1b1f27;
        gridline-color: #232732;
        border: 1px solid #252a35;
        border-radius: 8px;
        color: #eceff4;
        selection-background-color: #342c1c;
        selection-color: #f8e6bd;
    }}
    QHeaderView::section {{
        background-color: #1e222b;
        color: #cfd6e3;
        padding: 7px 10px;
        border: none;
        border-bottom: 1px solid #2a303d;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: #cfa24c;
        color: #111318;
        border: none;
        padding: 7px 16px;
        border-radius: 7px;
        font-weight: 600;
        min-width: 80px;
    }}
    QPushButton:hover {{
        background-color: #dfb460;
    }}
    QPushButton:pressed {{
        background-color: #b88c3a;
    }}
    QPushButton:disabled {{
        background-color: #2b303b;
        color: #6b7280;
    }}
    QPushButton[secondary="true"] {{
        background-color: #242934;
        color: #e2e6ee;
        border: 1px solid #303645;
    }}
    QPushButton[secondary="true"]:hover {{
        background-color: #2e3442;
    }}
    QPushButton[danger="true"] {{
        background-color: #c83737;
        color: #ffffff;
    }}
    QPushButton[danger="true"]:hover {{
        background-color: #b02b2b;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        padding: 6px 10px;
        border: 1px solid #2c3240;
        border-radius: 7px;
        background: #1b1f28;
        color: #eceff4;
        font-weight: 400;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 2px solid #d4a853;
    }}
    QComboBox::drop-down {{
        border: none;
        padding-right: 8px;
    }}
    QComboBox QAbstractItemView, QListWidget {{
        background: #1b1f28;
        color: #eceff4;
        border: 1px solid #2c3240;
        border-radius: 7px;
        selection-background-color: #342c1c;
        selection-color: #f8e6bd;
        font-weight: 400;
    }}
    QGroupBox {{
        font-weight: 400;
        border: 1px solid #252a35;
        border-radius: 10px;
        margin-top: 12px;
        padding-top: 14px;
        background: #161920;
        color: #eceff4;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: #d4a853;
        font-weight: 600;
    }}
    QStatusBar {{
        background: #14171e;
        border-top: 1px solid #242832;
        color: #8f98a8;
    }}
    QToolBar {{
        background: #14171e;
        border-bottom: 1px solid #242832;
        spacing: 4px;
        padding: 4px;
    }}
    QLabel {{
        color: #e5e9f0;
        font-weight: 400;
    }}
    QScrollBar:vertical {{
        width: 8px;
        background: #111318;
    }}
    QScrollBar::handle:vertical {{
        background: #353b48;
        border-radius: 4px;
        min-height: 20px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #4b5365;
    }}
    """


# ─── MODERN DARK (Smoked Obsidian Glass & Emerald-Gold) ──────────────────────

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
            stop:0 #0b0d12, stop:0.55 #12161f, stop:1 #0f1419);
        color: #f1f5f9;
    }}
    QCheckBox {{
        color: #e2e8f0;
        font-weight: 400;
        spacing: 6px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QMenuBar {{
        background-color: rgba(14, 17, 24, 220);
        border-bottom: 1px solid rgba(255, 255, 255, 0.07);
        padding: 2px;
    }}
    QMenuBar::item {{
        padding: 6px 12px;
        background: transparent;
        color: #e2e8f0;
    }}
    QMenuBar::item:selected {{
        background-color: rgba(212, 168, 83, 0.16);
        color: #f3d285;
        border-radius: 5px;
    }}
    QMenu {{
        background-color: rgba(18, 22, 30, 245);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 9px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 24px;
        color: #e2e8f0;
    }}
    QMenu::item:selected {{
        background-color: rgba(212, 168, 83, 0.22);
        color: #f3d285;
        border-radius: 5px;
    }}
    QTabWidget::pane {{
        border: 1px solid rgba(255, 255, 255, 0.08);
        background: rgba(22, 26, 35, 195);
        border-radius: 12px;
    }}
    QTabBar::tab {{
        background: rgba(14, 17, 24, 170);
        color: #8f9bad;
        padding: 8px 20px;
        margin-right: 3px;
        border-top-left-radius: 9px;
        border-top-right-radius: 9px;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        background: rgba(212, 168, 83, 0.15);
        color: #f3d285;
        border-bottom: 2px solid #d4a853;
    }}
    QTabBar::tab:hover {{
        background: rgba(255, 255, 255, 0.06);
        color: #f1f5f9;
    }}
    QTableWidget, QTableView {{
        background-color: rgba(20, 24, 33, 210);
        alternate-background-color: rgba(255, 255, 255, 0.025);
        gridline-color: rgba(255, 255, 255, 0.06);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 10px;
        color: #f1f5f9;
        selection-background-color: rgba(212, 168, 83, 0.22);
        selection-color: #ffffff;
    }}
    QHeaderView::section {{
        background-color: rgba(255, 255, 255, 0.05);
        color: #cbd5e1;
        padding: 7px 10px;
        border: none;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        font-weight: 600;
    }}
    QPushButton {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 #1d8a64, stop:1 #22a074);
        color: #ffffff;
        border: none;
        padding: 7px 16px;
        border-radius: 8px;
        font-weight: 600;
        min-width: 80px;
    }}
    QPushButton:hover {{
        background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 #187555, stop:1 #1e8f67);
    }}
    QPushButton:pressed {{
        background-color: #146347;
    }}
    QPushButton:disabled {{
        background-color: rgba(100, 110, 130, 0.28);
        color: #64748b;
    }}
    QPushButton[secondary="true"] {{
        background: rgba(255, 255, 255, 0.06);
        color: #e2e8f0;
        border: 1px solid rgba(255, 255, 255, 0.12);
    }}
    QPushButton[secondary="true"]:hover {{
        background: rgba(255, 255, 255, 0.11);
    }}
    QPushButton[danger="true"] {{
        background-color: #c83737;
        color: #ffffff;
    }}
    QPushButton[danger="true"]:hover {{
        background-color: #b02b2b;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        padding: 6px 10px;
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 8px;
        background: rgba(12, 15, 21, 185);
        color: #f1f5f9;
        font-weight: 400;
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 2px solid #d4a853;
    }}
    QComboBox::drop-down {{
        border: none;
        padding-right: 8px;
    }}
    QComboBox QAbstractItemView, QListWidget {{
        background: rgba(16, 20, 28, 245);
        color: #f1f5f9;
        border: 1px solid rgba(255, 255, 255, 0.11);
        selection-background-color: rgba(212, 168, 83, 0.25);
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
        background: rgba(22, 26, 35, 165);
        color: #f1f5f9;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: #e5be6e;
        font-weight: 600;
    }}
    QStatusBar {{
        background: rgba(12, 15, 21, 220);
        border-top: 1px solid rgba(255, 255, 255, 0.07);
        color: #8f9bad;
    }}
    QToolBar {{
        background: rgba(12, 15, 21, 220);
        border-bottom: 1px solid rgba(255, 255, 255, 0.07);
        spacing: 4px;
        padding: 4px;
    }}
    QLabel {{
        color: #e2e8f0;
        font-weight: 400;
    }}
    QScrollBar:vertical {{
        width: 8px;
        background: rgba(12, 15, 21, 120);
    }}
    QScrollBar::handle:vertical {{
        background: rgba(255, 255, 255, 0.18);
        border-radius: 4px;
        min-height: 20px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(212, 168, 83, 0.45);
    }}
    """
