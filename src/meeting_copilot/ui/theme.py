"""Tema claro y oscuro: grises neutros de Windows 11 (como Recortes) con el acento menta.

Es el único módulo con colores: monta la paleta de Qt y una hoja de estilos corta. Los widgets solo
llevan un `objectName` o una propiedad, y aquí se les da color. Por defecto sigue a Windows
(`QStyleHints.colorScheme()` y `colorSchemeChanged`); la configuración puede forzar uno.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

from meeting_copilot.core.model import Speaker, ThemeChoice

FONT_FILES = ("Sora.ttf", "AtkinsonHyperlegibleNext.ttf")
TITLE_FONT = "Sora"
TEXT_FONT = "Atkinson Hyperlegible Next"
FALLBACK_FONT = "Segoe UI"


@dataclass(frozen=True, slots=True)
class Palette:
    """Colores de un tema, en `#rrggbb`."""

    dark: bool
    background: str
    background_2: str
    card: str
    border: str
    text: str
    text_2: str
    text_3: str
    accent: str
    accent_text: str
    """Acento cuando es texto sobre el fondo (en claro, el menta no llega a 4,5:1)."""
    on_accent: str
    me: str
    others: str
    danger: str
    warning: str

    def speaker(self, speaker: Speaker) -> str:
        return self.me if speaker is Speaker.YO else self.others


NIGHT = Palette(
    dark=True,
    background="#202020",
    background_2="#2b2b2b",
    card="#272727",
    border="#3d3d3d",
    text="#ffffff",
    text_2="#d1d1d1",
    text_3="#a0a0a0",
    accent="#3fcf8e",
    accent_text="#4fd99a",
    on_accent="#0b1f16",
    me="#4fd99a",
    others="#7cc4fa",
    danger="#ff7b7b",
    warning="#f2cd5c",
)
DAY = Palette(
    dark=False,
    background="#f3f3f3",
    background_2="#ebebeb",
    card="#fbfbfb",
    border="#dadada",
    text="#1b1b1b",
    text_2="#4a4a4a",
    text_3="#616161",
    accent="#3fcf8e",
    accent_text="#0b7a4a",
    on_accent="#0b1f16",
    me="#0b7a4a",
    others="#0f5fb0",
    danger="#c42b1c",
    warning="#7a5d00",
)


def luminance(color: str) -> float:
    """Luminancia relativa de WCAG 2.x."""

    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    """Contraste de WCAG entre dos colores, de 1 a 21."""
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def text_pairs(p: Palette) -> list[tuple[str, str, str]]:
    """Cada texto con el fondo sobre el que va, para comprobar el contraste."""
    pairs: list[tuple[str, str, str]] = []
    for back_name in ("background", "background_2", "card"):
        for name in ("text", "text_2", "text_3", "accent_text", "me", "others", "danger"):
            pairs.append((name, back_name, getattr(p, name)))
        pairs.append(("warning", back_name, p.warning))
    pairs.append(("on_accent", "accent", p.on_accent))
    return pairs


def load_fonts() -> None:
    """Carga Sora y Atkinson Hyperlegible Next del paquete; si falta una, queda Segoe UI."""
    folder = files("meeting_copilot.ui") / "fonts"
    for name in FONT_FILES:
        data = (folder / name).read_bytes()
        QFontDatabase.addApplicationFontFromData(data)


def text_font(size: float = 10.5) -> QFont:
    font = QFont([TEXT_FONT, FALLBACK_FONT])
    font.setPointSizeF(size)
    return font


def stylesheet(p: Palette) -> str:
    return f"""
QWidget {{ color: {p.text}; }}
QMainWindow, QDialog {{ background: {p.background}; }}
#bar, #statusLine {{ background: {p.background_2}; border-color: {p.border}; }}
#bar {{ border-bottom: 1px solid {p.border}; }}
#statusLine {{ border-top: 1px solid {p.border}; color: {p.text_3}; }}
#appTitle, #sectionTitle {{ font-family: "{TITLE_FONT}"; font-weight: 600; }}
#sectionTitle {{ color: {p.text_3}; letter-spacing: 1px; }}
#muted, #hint {{ color: {p.text_3}; }}
#listening {{ color: {p.danger}; font-weight: 600; }}
QLineEdit, QComboBox, QListView, QTreeWidget, QTextEdit {{
    background: {p.card}; border: 1px solid {p.border}; border-radius: 6px; padding: 4px;
    selection-background-color: {p.accent}; selection-color: {p.on_accent};
}}
QPushButton, QToolButton {{
    background: {p.card}; border: 1px solid {p.border}; border-radius: 6px; padding: 5px 12px;
}}
QPushButton:hover, QToolButton:hover {{ border-color: {p.accent}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {p.text_3}; }}
QPushButton#primary {{
    background: {p.accent}; color: {p.on_accent}; border-color: {p.accent}; font-weight: 600;
}}
QPushButton#primary[listening="true"] {{
    background: {p.danger}; border-color: {p.danger}; color: {p.background};
}}
QPushButton#newPhrases {{ background: {p.accent}; color: {p.on_accent}; border-radius: 12px; }}
#noticeBand {{ background: {p.background_2}; border-top: 1px solid {p.border}; }}
#summaryZone {{ background: {p.background_2}; border-bottom: 1px solid {p.border}; }}
QLabel[severity="warning"] {{ color: {p.warning}; }}
QLabel[severity="error"] {{ color: {p.danger}; }}
QLabel[engine="ready"] {{ color: {p.accent_text}; }}
QLabel[engine="missing"] {{ color: {p.danger}; }}
QHeaderView::section {{
    background: {p.background_2}; color: {p.text_2}; border: none; padding: 4px;
}}
"""


def qt_palette(p: Palette) -> QPalette:
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: p.background,
        QPalette.ColorRole.WindowText: p.text,
        QPalette.ColorRole.Base: p.card,
        QPalette.ColorRole.AlternateBase: p.background_2,
        QPalette.ColorRole.Text: p.text,
        QPalette.ColorRole.Button: p.card,
        QPalette.ColorRole.ButtonText: p.text,
        QPalette.ColorRole.Highlight: p.accent,
        QPalette.ColorRole.HighlightedText: p.on_accent,
        QPalette.ColorRole.PlaceholderText: p.text_3,
        QPalette.ColorRole.ToolTipBase: p.card,
        QPalette.ColorRole.ToolTipText: p.text,
        QPalette.ColorRole.Link: p.accent_text,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(p.text_3))
    return palette


class ThemeController(QObject):
    """Sigue al tema de Windows o al de la configuración, y avisa con `changed` al cambiar."""

    changed = Signal()

    def __init__(self, app: QApplication, choice: ThemeChoice = ThemeChoice.SYSTEM) -> None:
        super().__init__(app)
        self._app = app
        self._choice = choice
        hints = QGuiApplication.styleHints()
        self.system_scheme = hints.colorScheme()
        """El esquema de Windows; solo se lee mientras se le sigue (forzar uno cambia el de Qt)."""
        hints.colorSchemeChanged.connect(self._on_system_change)
        self.set_choice(choice)

    @property
    def palette(self) -> Palette:
        if self._choice is ThemeChoice.DARK:
            return NIGHT
        if self._choice is ThemeChoice.LIGHT:
            return DAY
        return NIGHT if self.system_scheme == Qt.ColorScheme.Dark else DAY

    def set_choice(self, choice: ThemeChoice) -> None:
        """Fuerza un tema o vuelve a seguir a Windows (`unsetColorScheme`)."""
        self._choice = choice
        hints = QGuiApplication.styleHints()
        if choice is ThemeChoice.DARK:
            hints.setColorScheme(Qt.ColorScheme.Dark)
        elif choice is ThemeChoice.LIGHT:
            hints.setColorScheme(Qt.ColorScheme.Light)
        else:
            hints.unsetColorScheme()
            self.system_scheme = hints.colorScheme()
        self.apply()

    def apply(self) -> None:
        p = self.palette
        self._app.setPalette(qt_palette(p))
        self._app.setStyleSheet(stylesheet(p))
        self.changed.emit()

    def _on_system_change(self, scheme: Qt.ColorScheme) -> None:
        if self._choice is ThemeChoice.SYSTEM:
            self.system_scheme = scheme
            self.apply()
