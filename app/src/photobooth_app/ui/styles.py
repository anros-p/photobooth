"""QSS stylesheet and theme constants for photobooth kiosk UI."""

TOUCH_MIN = 80

BG_DARK = "#1a1a2e"
BG_CARD = "#16213e"
ACCENT = "#e94560"
ACCENT_HOVER = "#ff6b6b"
TEXT_PRIMARY = "#ffffff"
TEXT_SECONDARY = "#a8a8b3"
SUCCESS = "#4ecca3"
WARNING = "#ffd460"

KIOSK_STYLESHEET = f"""
QWidget {{
    background-color: {BG_DARK};
    color: {TEXT_PRIMARY};
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 18px;
}}

QPushButton {{
    background-color: {ACCENT};
    color: {TEXT_PRIMARY};
    border: none;
    border-radius: 12px;
    padding: 16px 32px;
    font-size: 20px;
    font-weight: bold;
    min-height: {TOUCH_MIN}px;
    min-width: {TOUCH_MIN}px;
}}

QPushButton:hover {{
    background-color: {ACCENT_HOVER};
}}

QPushButton:pressed {{
    background-color: #cc3350;
}}

QPushButton:disabled {{
    background-color: #444455;
    color: {TEXT_SECONDARY};
}}

QPushButton#secondary {{
    background-color: transparent;
    border: 2px solid {TEXT_SECONDARY};
    color: {TEXT_SECONDARY};
}}

QPushButton#secondary:hover {{
    border-color: {TEXT_PRIMARY};
    color: {TEXT_PRIMARY};
}}

QLabel {{
    background-color: transparent;
    color: {TEXT_PRIMARY};
}}

QLabel#title {{
    font-size: 48px;
    font-weight: bold;
}}

QLabel#subtitle {{
    font-size: 24px;
    color: {TEXT_SECONDARY};
}}

QScrollArea {{
    border: none;
}}

QScrollBar:vertical {{
    background: {BG_CARD};
    width: 8px;
}}

QScrollBar::handle:vertical {{
    background: {TEXT_SECONDARY};
    border-radius: 4px;
    min-height: 40px;
}}
"""
