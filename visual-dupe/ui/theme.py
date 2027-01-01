import os

from config.settings import get_resource_path

DARK_THEME = {
    "name": "dark",
    "label": "Obsidian Aurora",
    "bg": "#111318",
    "surface": "#1A1D24",
    "surface_alt": "#15181E",
    "border": "#2B303C",
    "border_strong": "#3B4254",
    "text": "#F3F4F6",
    "text_sec": "#B8C0CC",
    "text_muted": "#838C9B",
    # Electric Violet (primary / brand / CTA)
    "primary": "#8B5CF6",
    "primary_end": "#6D28D9",
    "primary_hover": "#A78BFA",
    "primary_bg": "#211A36",
    "primary_border": "#5B3FB3",
    "primary_text": "#DDD6FE",
    # Mint Emerald (keep / safe / savings)
    "keep": "#10B981",
    "keep_bg": "#0D2920",
    "keep_border": "#0F6A4F",
    "keep_text": "#6EE7B7",
    # Rose-Crimson (exact / cancel / recycle)
    "exact": "#F43F5E",
    "exact_hover": "#FB7185",
    "exact_bg": "#2F121B",
    "exact_border": "#8F223B",
    "exact_text": "#FDA4AF",
    # Sky Cyan (direct visual similar match)
    "sim": "#0EA5E9",
    "sim_bg": "#0D2636",
    "sim_border": "#145E85",
    "sim_text": "#7DD3FC",
    # Warm Marigold (indirect / chain warning)
    "warn": "#F59E0B",
    "warn_bg": "#2E2009",
    "warn_border": "#8A5C0C",
    "warn_text": "#FCD34D",
    # Drop zone
    "drop_bg": "#181626",
    "drop_bg_active": "#241D3D",
    "drop_border": "#7C5CE6",
    "drop_border_active": "#A78BFA",
    # Scrollbar
    "scroll_track": "#15181E",
    "scroll_handle": "#343B4A",
    "scroll_handle_hover": "#4B5569",
    "disabled_bg": "#232732",
    "disabled_fg": "#646D7D",
}

LIGHT_THEME = {
    "name": "light",
    "label": "Paper Aurora",
    "bg": "#F6F7FA",
    "surface": "#FFFFFF",
    "surface_alt": "#F0F2F6",
    "border": "#DFE3EB",
    "border_strong": "#CBD2DF",
    "text": "#111827",
    "text_sec": "#4B5563",
    "text_muted": "#6B7280",
    "primary": "#7C3AED",
    "primary_end": "#5B21B6",
    "primary_hover": "#6D28D9",
    "primary_bg": "#F3EEFF",
    "primary_border": "#C4B5FD",
    "primary_text": "#5B21B6",
    "keep": "#059669",
    "keep_bg": "#E6F9F2",
    "keep_border": "#6EE7B7",
    "keep_text": "#047857",
    "exact": "#E11D48",
    "exact_hover": "#BE123C",
    "exact_bg": "#FFE9EE",
    "exact_border": "#FDA4AF",
    "exact_text": "#BE123C",
    "sim": "#0284C7",
    "sim_bg": "#E6F5FD",
    "sim_border": "#7DD3FC",
    "sim_text": "#0369A1",
    "warn": "#D97706",
    "warn_bg": "#FFF5E0",
    "warn_border": "#FCD34D",
    "warn_text": "#B45309",
    "drop_bg": "#F4F0FF",
    "drop_bg_active": "#EAE2FF",
    "drop_border": "#8B5CF6",
    "drop_border_active": "#6D28D9",
    "scroll_track": "#EEF0F5",
    "scroll_handle": "#C4CBD8",
    "scroll_handle_hover": "#9CA6B8",
    "disabled_bg": "#E5E7EB",
    "disabled_fg": "#9CA3AF",
}

_CHECK_SVG = get_resource_path(os.path.join("ui", "assets", "check_white.svg"))


def get_theme(name: str = "dark") -> dict:
    return LIGHT_THEME if str(name).lower() == "light" else DARK_THEME


def check_icon_url() -> str:
    return _CHECK_SVG.replace("\\", "/")


def checkbox_qss(t: dict, accent: str | None = None, text_color: str | None = None) -> str:
    acc = accent or t["exact"]
    txt = text_color or t["text"]
    icon_path = check_icon_url()
    img_rule = f"image: url('{icon_path}');" if os.path.exists(_CHECK_SVG) else ""
    return f"""
        QCheckBox {{
            background: transparent;
            color: {txt};
            spacing: 8px;
        }}
        QCheckBox::indicator {{
            width: 16px;
            height: 16px;
            border-radius: 4px;
            border: 1.5px solid {t['border_strong']};
            background: {t['surface']};
        }}
        QCheckBox::indicator:hover {{
            border-color: {acc};
        }}
        QCheckBox::indicator:checked {{
            background: {acc};
            border: 1.5px solid {acc};
            {img_rule}
        }}
        QCheckBox::indicator:disabled {{
            background: {t['disabled_bg']};
            border-color: {t['border']};
        }}
        QCheckBox:focus {{
            outline: none;
        }}
        QCheckBox::indicator:focus {{
            border: 2px solid {t['sim']};
        }}
    """


def build_global_stylesheet(t: dict) -> str:
    return f"""
        QMainWindow, QDialog {{
            background-color: {t['bg']};
            color: {t['text']};
        }}
        QWidget {{
            color: {t['text']};
            font-family: 'Segoe UI', 'Arial', sans-serif;
            font-size: 13px;
        }}
        QLabel {{
            background: transparent;
        }}
        QToolTip {{
            background-color: {t['surface']};
            color: {t['text']};
            border: 1px solid {t['border_strong']};
            border-radius: 6px;
            padding: 6px 8px;
            font-size: 12px;
        }}
        QScrollBar:vertical {{
            background: {t['scroll_track']};
            width: 10px;
            margin: 2px;
            border-radius: 5px;
        }}
        QScrollBar::handle:vertical {{
            background: {t['scroll_handle']};
            border-radius: 5px;
            min-height: 36px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {t['scroll_handle_hover']};
        }}
        QScrollBar:horizontal {{
            background: {t['scroll_track']};
            height: 10px;
            margin: 2px;
            border-radius: 5px;
        }}
        QScrollBar::handle:horizontal {{
            background: {t['scroll_handle']};
            border-radius: 5px;
            min-width: 36px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {t['scroll_handle_hover']};
        }}
        QScrollBar::add-line, QScrollBar::sub-line {{
            border: none;
            background: none;
            width: 0px;
            height: 0px;
        }}
        QScrollBar::add-page, QScrollBar::sub-page {{
            background: none;
        }}
        QPushButton:focus {{
            border: 2px solid {t['sim']};
        }}
        QMessageBox {{
            background-color: {t['surface']};
        }}
        QMessageBox QLabel {{
            color: {t['text']};
            background: transparent;
        }}
        QMessageBox QPushButton {{
            background: {t['surface_alt']};
            color: {t['text']};
            border: 1px solid {t['border_strong']};
            border-radius: 8px;
            padding: 6px 18px;
            min-width: 78px;
            font-weight: 600;
        }}
        QMessageBox QPushButton:hover {{
            background: {t['primary_bg']};
            border-color: {t['primary_border']};
        }}
    """


def similarity_explanation(value: float) -> tuple[str, str, str]:
    """
    Returns (heading, plain_english_description, theme_role) for a similarity threshold.
    theme_role is one of: 'sim', 'keep', 'warn', 'exact'.
    """
    v = int(round(value))
    if v >= 95:
        return (
            f"Nearly identical ({v}%)",
            "Only catches tiny edits, metadata changes, or very light re-saves. Safest when you want minimal false matches.",
            "sim",
        )
    if v >= 85:
        return (
            f"Balanced ({v}% — recommended)",
            "Catches resized copies, compressed JPEGs, and format conversions while keeping unrelated photos separate.",
            "keep",
        )
    if v >= 70:
        return (
            f"Broad ({v}%)",
            "Finds more look-alikes such as burst shots or lighting changes. Review groups carefully before recycling.",
            "warn",
        )
    return (
        f"Very broad ({v}%)",
        "May group completely different photos that share colors or layout. Only recommended for manual inspection.",
        "exact",
    )


def format_file_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    if size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
