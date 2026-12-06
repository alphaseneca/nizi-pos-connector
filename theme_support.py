"""
Shared Apple HIG / SwiftUI-inspired theme tokens, SVG icon tinting,
and unified stylesheets for PyQt6 desktop panels, dialogs, and the web dashboard.
"""

from __future__ import annotations

import os
import platform
import subprocess
from typing import Optional


def _windows_prefers_light_theme() -> bool:
    try:
        import winreg

        personalize = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, personalize) as key:
            apps_use_light, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return int(apps_use_light) == 1
    except Exception:
        return False


def _macos_prefers_dark_theme() -> bool:
    try:
        res = subprocess.run(
            ["defaults", "read", "-g", "AppleInterfaceStyle"],
            capture_output=True,
            text=True,
            check=False,
        )
        return res.returncode == 0 and "dark" in (res.stdout or "").strip().lower()
    except Exception:
        return False


def _linux_prefers_dark_theme() -> bool:
    try:
        res = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and "dark" in (res.stdout or "").lower():
            return True
    except Exception:
        pass

    for key in ("GTK_THEME", "QT_STYLE_OVERRIDE", "COLORFGBG"):
        val = (os.environ.get(key) or "").lower()
        if "dark" in val:
            return True
    return False


def prefers_light_theme(*, palette_lightness: Optional[int] = None) -> bool:
    try:
        from config import config

        mode = getattr(config, "theme_mode", "auto")
        if mode == "light":
            return True
        if mode == "dark":
            return False
    except Exception:
        pass

    sys_name = platform.system()
    if sys_name == "Windows":
        return _windows_prefers_light_theme()
    if sys_name == "Darwin":
        return not _macos_prefers_dark_theme()
    if sys_name == "Linux":
        return not _linux_prefers_dark_theme()
    if palette_lightness is not None:
        return palette_lightness > 127
    return True


def get_theme_tokens(is_light: bool) -> dict[str, str | int]:
    """Centralized Apple HIG / SwiftUI tokens for desktop Qt and web UI."""
    sys_name = platform.system()
    if sys_name == "Darwin":
        font_family = "'.AppleSystemUIFont', 'Helvetica Neue', sans-serif"
        mono_family = "'Menlo', 'Monaco', monospace"
    elif sys_name == "Windows":
        font_family = "'Segoe UI', 'Inter', 'Arial', sans-serif"
        mono_family = "'Cascadia Mono', 'Consolas', monospace"
    else:
        font_family = "'Inter', 'Ubuntu', 'DejaVu Sans', sans-serif"
        mono_family = "'JetBrains Mono', 'DejaVu Sans Mono', monospace"

    metrics: dict[str, str | int] = {
        "border_radius_lg": "12px",
        "border_radius_md": "8px",
        "border_radius_sm": "6px",
        "layout_margin_lg": 16,
        "layout_margin_md": 12,
        "spacing_lg": 14,
        "spacing_md": 10,
        "font_family": font_family,
        "mono_family": mono_family,
        "font_size_base": "10pt",
        "font_size_sm": "9pt",
        "font_size_xs": "8pt",
        "font_size_lg": "11pt",
        "font_size_xl": "14pt",
        "dropdown_padding": "4px",
        "dropdown_item_padding": "5px 10px",
        "dropdown_item_margin": "1px 0px",
        "dropdown_item_min_height": "22px",
        "input_padding": "6px 10px",
        "button_padding": "7px 14px",
    }

    if is_light:
        colors: dict[str, str | int] = {
            "window_bg": "#F2F2F7",
            "card_bg": "#FFFFFF",
            "card_bg_hover": "#F9F9FB",
            "input_bg": "#FFFFFF",
            "tertiary_bg": "#E5E5EA",
            "segmented_track": "#E2E2E8",
            "segmented_thumb": "#FFFFFF",
            "tab_hover_bg": "rgba(0, 0, 0, 0.05)",
            "border": "#D8D8DF",
            "border_hover": "#C7C7CC",
            "border_active": "#EF4444",
            "separator": "#E5E5EA",
            "text_primary": "#1C1C1E",
            "text_secondary": "#3A3A3C",
            "text_muted": "#5C5C62",
            "text_disabled": "#9CA3AF",
            "selection_bg": "#FEF2F2",
            "selection_text": "#DC2626",
            "placeholder": "#8E8E93",
            "secondary_bg": "#FFFFFF",
            "secondary_hover_bg": "#F5F5F7",
            "secondary_pressed_bg": "#EBEBF0",
            "secondary_hover_border": "#C7C7CC",
            "accent": "#EF4444",
            "accent_bright": "#DC2626",
            "accent_pressed": "#B91C1C",
            "accent_disabled": "#F5B5B5",
            "accent_disabled_border": "#EFA0A0",
            "accent_disabled_text": "#FFFFFF",
            "accent_glow": "rgba(239, 68, 68, 0.24)",
            "accent_tint_bg": "#FEF2F2",
            "accent_tint_border": "#FECACA",
            "success": "#34C759",
            "success_text": "#1E8E3E",
            "success_bg": "#EAF9EE",
            "success_border": "#BFECCB",
            "danger": "#FF3B30",
            "danger_bg": "#FFF1F0",
            "danger_hover_bg": "#FFE4E2",
            "danger_text": "#D70015",
            "danger_border": "#FFD1CE",
            "warning": "#FF9F0A",
            "warning_bg": "#FFF7E8",
            "warning_hover_bg": "#FFEFD2",
            "warning_text": "#B25000",
            "warning_border": "#FFE1B0",
            "info": "#007AFF",
            "info_bg": "#EBF3FF",
            "ghost_text": "#6E6E73",
            "ghost_hover_bg": "#E5E5EA",
            "ghost_hover_text": "#1C1C1E",
            "radio_border": "#C7C7CC",
            "radio_hover_border": "#C7C7CC",
            "progress_bg": "#F2F2F7",
            "progress_bar_bg": "#E5E5EA",
            "dialog_bg": "#F2F2F7",
            "slider_groove": "#D1D1D6",
            "slider_handle": "#FFFFFF",
            "slider_handle_border": "#C7C7CC",
        }
    else:
        colors = {
            "window_bg": "#1C1C1E",
            "card_bg": "#2C2C2E",
            "card_bg_hover": "#3A3A3C",
            "input_bg": "#1C1C1E",
            "tertiary_bg": "#3A3A3C",
            "segmented_track": "#1C1C1E",
            "segmented_thumb": "#4E4E54",
            "tab_hover_bg": "rgba(255, 255, 255, 0.06)",
            "border": "#424246",
            "border_hover": "#48484A",
            "border_active": "#EF4444",
            "separator": "#38383A",
            "text_primary": "#F5F5F7",
            "text_secondary": "#D1D1D6",
            "text_muted": "#AEAEB4",
            "text_disabled": "#73737A",
            "selection_bg": "#3B1A1B",
            "selection_text": "#FCA5A5",
            "placeholder": "#7C7C82",
            "secondary_bg": "#3A3A3C",
            "secondary_hover_bg": "#48484A",
            "secondary_pressed_bg": "#2C2C2E",
            "secondary_hover_border": "#48484A",
            "accent": "#EF4444",
            "accent_bright": "#F87171",
            "accent_pressed": "#DC2626",
            "accent_disabled": "#4A2426",
            "accent_disabled_border": "#683235",
            "accent_disabled_text": "#B88A8C",
            "accent_glow": "rgba(239, 68, 68, 0.26)",
            "accent_tint_bg": "#3B1A1B",
            "accent_tint_border": "#7F1D1D",
            "success": "#30D158",
            "success_text": "#30D158",
            "success_bg": "#173321",
            "success_border": "#235233",
            "danger": "#FF453A",
            "danger_bg": "#3B1A1B",
            "danger_hover_bg": "#4C2122",
            "danger_text": "#FF6961",
            "danger_border": "#63292B",
            "warning": "#FF9F0A",
            "warning_bg": "#382812",
            "warning_hover_bg": "#4A3416",
            "warning_text": "#FFB340",
            "warning_border": "#63461D",
            "info": "#0A84FF",
            "info_bg": "#182D47",
            "ghost_text": "#98989D",
            "ghost_hover_bg": "#3A3A3C",
            "ghost_hover_text": "#F5F5F7",
            "radio_border": "#48484A",
            "radio_hover_border": "#48484A",
            "progress_bg": "#1C1C1E",
            "progress_bar_bg": "#3A3A3C",
            "dialog_bg": "#1C1C1E",
            "slider_groove": "#48484A",
            "slider_handle": "#F5F5F7",
            "slider_handle_border": "#636366",
        }

    return {**metrics, **colors}


def get_flyout_stylesheet(is_light: bool, arrow_path: str) -> str:
    """Generates the SwiftUI / Apple HIG stylesheet for TrayFlyout."""
    c = get_theme_tokens(is_light)
    return f"""
* {{ font-family: {c['font_family']}; }}
QWidget#mainWindow {{ background-color: {c['window_bg']}; }}
QScrollArea {{ background: transparent; border: none; }}
QWidget#scrollContent {{ background-color: {c['window_bg']}; }}

QLabel#headerTitle {{
    font-size: 12pt;
    font-weight: 700;
    color: {c['text_primary']};
    letter-spacing: -0.2px;
    background: transparent;
}}
QLabel#headerSubtitle {{
    font-family: {c['mono_family']};
    font-size: 8pt;
    color: {c['text_muted']};
    background: transparent;
}}
QLabel#versionLabel {{
    font-family: {c['mono_family']};
    font-size: 8pt;
    font-weight: 600;
    color: {c['text_muted']};
    background-color: {c['tertiary_bg']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 2px 8px;
}}
QLabel#sectionHeader {{
    font-size: 8pt;
    font-weight: 700;
    color: {c['text_muted']};
    letter-spacing: 0.4px;
    background: transparent;
    padding-left: 2px;
}}
QLabel#statusLabel {{
    font-size: 11.5pt;
    font-weight: 700;
    background: transparent;
    border: none;
    color: {c['text_primary']};
}}
QLabel#statusLabel[state="connected"] {{ color: {c['success_text']}; }}
QLabel#statusLabel[state="disconnected"] {{ color: {c['text_primary']}; }}
QLabel#instructionLabel {{
    font-size: 8.5pt;
    color: {c['text_muted']};
    background: transparent;
    border: none;
}}
QLabel#sectionTitle {{
    font-size: 10pt;
    font-weight: 600;
    color: {c['text_primary']};
    background: transparent;
}}
QLabel#fieldLabel {{
    font-size: 8.5pt;
    color: {c['text_secondary']};
    font-weight: 600;
    margin-top: 4px;
    margin-bottom: 1px;
    padding-left: 2px;
    background: transparent;
}}
QLabel#modeLabel {{
    font-size: 9.5pt;
    color: {c['text_primary']};
    font-weight: 500;
    background: transparent;
}}
QLabel#valueBadge {{
    font-family: {c['mono_family']};
    font-size: 8.5pt;
    font-weight: 600;
    color: {c['text_secondary']};
    background-color: {c['tertiary_bg']};
    border-radius: 6px;
    padding: 2px 7px;
}}

QFrame#statusCard, QFrame#groupedCard {{
    background-color: {c['card_bg']};
    border: 1px solid {c['border']};
    border-radius: {c['border_radius_lg']};
}}
QFrame#updateBanner {{
    background-color: {c['warning_bg']};
    border: 1px solid {c['warning_border']};
    border-radius: {c['border_radius_md']};
}}
QFrame#separator, QFrame#hairline {{
    background-color: {c['separator']};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

QLabel#imagePreview {{
    border: 1px solid {c['border']};
    border-radius: {c['border_radius_md']};
    background-color: {c['window_bg']};
    color: {c['placeholder']};
    font-size: 8.5pt;
    font-weight: 500;
}}
QTextEdit#logDisplay {{
    background-color: {c['window_bg']};
    border: 1px solid {c['border']};
    border-radius: {c['border_radius_md']};
    font-family: {c['mono_family']};
    font-size: 8.5pt;
    color: {c['text_primary']};
    padding: 8px;
}}

QComboBox {{
    font-size: 9.5pt;
    padding: 0px 10px;
    border: 1px solid {c['border']};
    border-radius: {c['border_radius_md']};
    background-color: {c['input_bg']};
    color: {c['text_primary']};
    min-height: 30px;
}}
QComboBox:hover {{ border-color: {c['border_hover']}; }}
QComboBox:focus {{ border-color: {c['accent']}; }}
QComboBox:disabled {{ background-color: {c['window_bg']}; color: {c['text_muted']}; }}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 28px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{ image: url({arrow_path}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    font-size: 9.5pt;
    border: 1px solid {c['border']};
    border-radius: 8px;
    background-color: {c['card_bg']};
    selection-background-color: {c['selection_bg']};
    selection-color: {c['selection_text']};
    outline: 0;
    padding: 4px;
}}
QComboBox QAbstractItemView::item {{
    padding: 0px 10px;
    min-height: 28px;
    border-radius: 6px;
    color: {c['text_primary']};
}}
QComboBox QAbstractItemView::item:hover {{
    background-color: {c['selection_bg']};
    color: {c['selection_text']};
}}

QLineEdit {{
    font-size: 9.5pt;
    padding: 0px 10px;
    border: 1px solid {c['border']};
    border-radius: {c['border_radius_md']};
    background-color: {c['input_bg']};
    color: {c['text_primary']};
    min-height: 30px;
}}
QLineEdit:hover {{ border-color: {c['border_hover']}; }}
QLineEdit:focus {{ border: 1.5px solid {c['accent']}; }}
QLineEdit::placeholder {{ color: {c['placeholder']}; }}
QLineEdit::selection, QTextEdit::selection {{ background-color: {c['accent']}; color: #ffffff; }}

QTextEdit {{
    font-size: 9.5pt;
    padding: 6px 10px;
    border: 1px solid {c['border']};
    border-radius: {c['border_radius_md']};
    background-color: {c['input_bg']};
    color: {c['text_primary']};
}}
QTextEdit:hover {{ border-color: {c['border_hover']}; }}
QTextEdit:focus {{ border: 1.5px solid {c['accent']}; }}

QPushButton#primaryBtn, QPushButton#connectBtn {{
    font-size: 9.5pt;
    padding: 0px 14px;
    background-color: {c['accent']};
    color: #ffffff;
    border: none;
    border-radius: {c['border_radius_md']};
    font-weight: 600;
    min-height: 30px;
}}
QPushButton#primaryBtn:hover, QPushButton#connectBtn:hover {{ background-color: {c['accent_bright']}; }}
QPushButton#primaryBtn:pressed, QPushButton#connectBtn:pressed {{ background-color: {c['accent_pressed']}; }}
QPushButton#primaryBtn:disabled, QPushButton#connectBtn:disabled {{
    background-color: {c['accent_disabled']};
    border: 1px solid {c['accent_disabled_border']};
    color: {c['accent_disabled_text']};
}}

QPushButton#secondaryBtn, QPushButton#disconnectBtn {{
    font-size: 9.5pt;
    padding: 0px 14px;
    background-color: {c['secondary_bg']};
    color: {c['text_primary']};
    border: 1px solid {c['border']};
    border-radius: {c['border_radius_md']};
    font-weight: 500;
    min-height: 30px;
}}
QPushButton#secondaryBtn:hover, QPushButton#disconnectBtn:hover {{
    background-color: {c['secondary_hover_bg']};
    border-color: {c['secondary_hover_border']};
}}
QPushButton#secondaryBtn:pressed, QPushButton#disconnectBtn:pressed {{
    background-color: {c['secondary_pressed_bg']};
}}
QPushButton#secondaryBtn:disabled {{
    color: {c['text_disabled']};
    background-color: {c['window_bg']};
    border-color: {c['border']};
}}
QPushButton#themeToggleBtn {{
    background-color: {c['tertiary_bg']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 0px;
}}
QPushButton#themeToggleBtn:hover {{
    background-color: {c['secondary_hover_bg']};
    border-color: {c['border_hover']};
}}

QPushButton#tonalBtn {{
    font-size: 9.5pt;
    padding: 0px 14px;
    background-color: {c['accent_tint_bg']};
    color: {c['accent']};
    border: 1px solid {c['accent_tint_border']};
    border-radius: {c['border_radius_md']};
    font-weight: 600;
    min-height: 30px;
}}
QPushButton#tonalBtn:hover {{ background-color: {c['selection_bg']}; }}

QPushButton#dangerBtn {{
    font-size: 9.5pt;
    padding: 0px 14px;
    background-color: {c['danger_bg']};
    color: {c['danger_text']};
    border: 1px solid {c['danger_border']};
    border-radius: {c['border_radius_md']};
    font-weight: 600;
    min-height: 30px;
}}
QPushButton#dangerBtn:hover {{ background-color: {c['danger_hover_bg']}; }}

QPushButton#warningBtn {{
    font-size: 9.5pt;
    padding: 0px 14px;
    background-color: {c['warning_bg']};
    color: {c['warning_text']};
    border: 1px solid {c['warning_border']};
    border-radius: {c['border_radius_md']};
    font-weight: 600;
    min-height: 26px;
}}
QPushButton#warningBtn:hover {{ background-color: {c['warning_hover_bg']}; }}

QPushButton#ghostBtn {{
    font-size: 9pt;
    font-weight: 500;
    padding: 0px 10px;
    background: transparent;
    color: {c['ghost_text']};
    border: none;
    border-radius: {c['border_radius_sm']};
    min-height: 26px;
}}
QPushButton#ghostBtn:hover {{
    background-color: {c['ghost_hover_bg']};
    color: {c['ghost_hover_text']};
}}

QRadioButton {{ font-size: 9.5pt; color: {c['text_primary']}; spacing: 8px; padding: 4px; }}
QRadioButton::indicator {{
    width: 15px; height: 15px;
    border: 1.5px solid {c['radio_border']};
    border-radius: 8px;
    background: transparent;
}}
QRadioButton::indicator:hover {{ border-color: {c['radio_hover_border']}; }}
QRadioButton::indicator:checked {{
    border: 1.5px solid {c['accent']};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.45, fx:0.5, fy:0.5, stop:0 {c['accent']}, stop:0.55 {c['accent']}, stop:0.6 transparent, stop:1 transparent);
}}

QSlider::groove:horizontal {{
    border-radius: 3px;
    height: 4px;
    background: {c['slider_groove']};
}}
QSlider::sub-page:horizontal {{
    background: {c['accent']};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: {c['slider_handle']};
    border: 1px solid {c['slider_handle_border']};
    width: 16px;
    height: 16px;
    margin-top: -7px;
    margin-bottom: -7px;
    border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{ border-color: {c['accent']}; }}
QSlider::handle:horizontal:pressed {{ background: {c['accent']}; border-color: {c['accent']}; }}

QDialog {{ background-color: {c['window_bg']}; }}
    """


def get_dialog_stylesheet(is_light: bool) -> str:
    """Centralized Apple HIG / SwiftUI dialog stylesheet."""
    c = get_theme_tokens(is_light)
    return f"""
        * {{ font-family: {c['font_family']}; }}
        QDialog {{
            background-color: {c['dialog_bg']};
            color: {c['text_primary']};
            border: none;
        }}
        QLabel {{
            background: transparent;
            color: {c['text_primary']};
        }}
        QLabel#sectionHeader {{
            font-size: 8pt;
            font-weight: 700;
            color: {c['text_muted']};
            letter-spacing: 0.4px;
            padding-left: 2px;
        }}
        QFrame#groupedCard, QFrame#legacyCard {{
            background-color: {c['card_bg']};
            border: 1px solid {c['border']};
            border-radius: 10px;
        }}
        QFrame#hairline {{
            background-color: {c['separator']};
            max-height: 1px;
            min-height: 1px;
            border: none;
        }}
        QLineEdit {{
            font-size: 9.5pt;
            padding: 0px 10px;
            border: 1px solid {c['border']};
            border-radius: 8px;
            background-color: {c['input_bg']};
            color: {c['text_primary']};
        }}
        QLineEdit:hover {{ border: 1px solid {c['border_hover']}; }}
        QLineEdit:focus {{ border: 1.5px solid {c['accent']}; }}
        QLineEdit:disabled {{
            background-color: {c['window_bg']};
            color: {c['text_muted']};
            border-color: {c['border']};
        }}
        QLineEdit::placeholder {{ color: {c['placeholder']}; }}
        QListWidget {{
            background-color: {c['input_bg']};
            border: 1px solid {c['border']};
            border-radius: 8px;
            color: {c['text_primary']};
            font-size: 9pt;
            font-family: {c['mono_family']};
            padding: 4px;
            outline: none;
        }}
        QListWidget:disabled {{
            background-color: {c['window_bg']};
            color: {c['text_muted']};
            border-color: {c['border']};
        }}
        QListWidget::item {{
            padding: 0px 10px;
            min-height: 28px;
            border-radius: 6px;
            border: none;
            outline: none;
            color: {c['text_primary']};
        }}
        QListWidget::item:hover {{
            background-color: {c['secondary_hover_bg']};
        }}
        QListWidget::item:selected {{
            background-color: {c['selection_bg']};
            color: {c['selection_text']};
            font-weight: 600;
            outline: none;
        }}
        QRadioButton {{
            font-size: 9.5pt;
            font-weight: 500;
            color: {c['text_primary']};
            spacing: 8px;
            padding: 2px 0px;
            outline: none;
        }}
        QRadioButton::indicator {{
            width: 15px;
            height: 15px;
            border: 1.5px solid {c['radio_border']};
            border-radius: 8px;
            background-color: {c['input_bg']};
        }}
        QRadioButton::indicator:hover {{ border-color: {c['radio_hover_border']}; }}
        QRadioButton::indicator:checked {{
            border: 1.5px solid {c['accent']};
            background: qradialgradient(cx:0.5, cy:0.5, radius:0.42, fx:0.5, fy:0.5, stop:0 {c['accent']}, stop:0.6 {c['accent']}, stop:0.7 transparent, stop:1 transparent);
        }}
        QPushButton#yesBtn, QPushButton#saveBtn {{
            background-color: {c['accent']};
            color: #ffffff;
            border: none;
            border-radius: 8px;
            padding: 0px 18px;
            font-size: 9.5pt;
            font-weight: 600;
            min-height: 36px;
        }}
        QPushButton#yesBtn:hover, QPushButton#saveBtn:hover {{ background-color: {c['accent_bright']}; }}
        QPushButton#yesBtn:pressed, QPushButton#saveBtn:pressed {{ background-color: {c['accent_pressed']}; }}

        QPushButton#noBtn, QPushButton#cancelBtn {{
            background-color: {c['secondary_bg']};
            color: {c['text_secondary']};
            border: 1px solid {c['border']};
            border-radius: 8px;
            padding: 0px 16px;
            font-size: 9.5pt;
            font-weight: 500;
            min-height: 36px;
        }}
        QPushButton#noBtn:hover, QPushButton#cancelBtn:hover {{
            background-color: {c['secondary_hover_bg']};
            color: {c['text_primary']};
        }}

        QPushButton#actionBtn {{
            background-color: {c['secondary_bg']};
            color: {c['text_primary']};
            border: 1px solid {c['border']};
            border-radius: 8px;
            padding: 0px 12px;
            font-size: 9pt;
            font-weight: 500;
        }}
        QPushButton#actionBtn:hover {{ background-color: {c['secondary_hover_bg']}; border-color: {c['border_hover']}; }}
        QPushButton#actionBtn:pressed {{ background-color: {c['secondary_pressed_bg']}; }}
        QPushButton#actionBtn:disabled {{
            background-color: {c['window_bg']};
            border-color: {c['border']};
            color: {c['text_disabled']};
        }}

        QPushButton#tonalActionBtn {{
            background-color: {c['accent_tint_bg']};
            color: {c['accent']};
            border: 1px solid {c['accent_tint_border']};
            border-radius: 8px;
            padding: 0px 12px;
            font-size: 9pt;
            font-weight: 600;
        }}
        QPushButton#tonalActionBtn:hover {{ background-color: {c['selection_bg']}; }}

        QPushButton#subtleActionBtn {{
            background-color: {c['window_bg']};
            color: {c['text_secondary']};
            border: 1px solid {c['border']};
            border-radius: 8px;
            padding: 0px 14px;
            font-size: 9pt;
            font-weight: 500;
        }}
        QPushButton#subtleActionBtn:hover {{
            background-color: {c['secondary_hover_bg']};
            color: {c['text_primary']};
            border-color: {c['border_hover']};
        }}
    """


def get_progress_dialog_stylesheet(is_light: bool) -> str:
    """Generates the Apple HIG stylesheet for progress dialogs."""
    c = get_theme_tokens(is_light)
    return f"""
        * {{ font-family: {c['font_family']}; }}
        QProgressDialog {{
            background-color: {c['progress_bg']};
            color: {c['text_primary']};
            border: none;
            padding: 22px;
        }}
        QLabel {{
            color: {c['text_primary']};
            font-size: 12pt;
            font-weight: 700;
            margin-bottom: 10px;
        }}
        QPushButton {{
            border-radius: 8px;
            padding: 0px 18px;
            font-size: 9.5pt;
            font-weight: 500;
            color: {c['text_primary']};
            border: 1px solid {c['border']};
            background-color: {c['secondary_bg']};
            min-height: 36px;
        }}
        QPushButton:hover {{ background-color: {c['secondary_hover_bg']}; }}
        QProgressBar {{
            height: 8px;
            border-radius: 4px;
            background-color: {c['progress_bar_bg']};
            border: none;
            margin: 8px 0px 18px 0px;
            qproperty-alignment: AlignCenter;
            qproperty-textVisible: false;
        }}
        QProgressBar::chunk {{
            border-radius: 4px;
            background-color: {c['accent']};
        }}
    """


def get_web_theme_css(is_light: bool) -> str:
    """Generates the dynamic CSS variables block for the web server."""
    t = get_theme_tokens(is_light)
    return f"""
/* Auto-generated Apple HIG theme tokens from theme_support.py */
:root {{
    --bg-primary: {t['window_bg']};
    --bg-secondary: {t['tertiary_bg']};
    --bg-card: {t['card_bg']};
    --bg-card-hover: {t['card_bg_hover']};
    --bg-input: {t['input_bg']};
    --border-color: {t['border']};
    --border-active: {t['border_active']};
    --text-primary: {t['text_primary']};
    --text-secondary: {t['text_secondary']};
    --text-muted: {t['text_muted']};
    --accent: {t['accent']};
    --accent-bright: {t['accent_bright']};
    --accent-glow: {t['accent_glow']};
    --success: {t['success']};
    --success-bg: {t['success_bg']};
    --danger: {t['danger']};
    --danger-bg: {t['danger_bg']};
    --warning: {t['warning']};
    --warning-bg: {t['warning_bg']};
    --info: {t['info']};
    --info-bg: {t['info_bg']};
    --radius: {t['border_radius_lg']};
    --radius-sm: {t['border_radius_md']};
    --shadow: {'0 1px 3px rgba(0, 0, 0, 0.06), 0 1px 2px rgba(0, 0, 0, 0.04)' if is_light else '0 2px 10px rgba(0, 0, 0, 0.28)'};
    --transition: 0.2s cubic-bezier(0.16, 1, 0.3, 1);
    --font-sans: {t['font_family']};
    --font-mono: {t['mono_family']};
}}
"""
