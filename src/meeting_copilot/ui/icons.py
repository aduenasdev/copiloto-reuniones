"""Iconos SVG propios del proyecto (`ui/icons/`), pintados con el color del tema activo.

Cada SVG dibuja con `currentColor`; al cargarlo se cambia por el color que toca, así que el mismo
fichero sirve en claro y en oscuro. El punto rojo de «escuchando» tiene su propio color.
"""

from __future__ import annotations

from enum import StrEnum
from importlib.resources import files

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

SIZES = (16, 20, 24, 32, 48, 64)


class Icon(StrEnum):
    APP = "app"
    APP_LISTENING = "app-listening"
    START = "start"
    STOP = "stop"
    SAVE = "save"
    SETTINGS = "settings"
    MEETINGS = "meetings"
    FOLDER = "folder"
    QUIT = "quit"
    WARNING = "warning"
    ERROR = "error"
    DELETE = "delete"
    REFRESH = "refresh"
    SHOW = "show"
    CLOSE = "close"
    DOT = "dot"
    DOWN = "down"
    COLLAPSE = "collapse"
    EXPAND = "expand"


def svg(icon: Icon) -> str:
    return (files("meeting_copilot.ui") / "icons" / f"{icon.value}.svg").read_text(encoding="utf-8")


def renderer(icon: Icon, color: str) -> QSvgRenderer:
    data = QByteArray(svg(icon).replace("currentColor", color).encode("utf-8"))
    return QSvgRenderer(data)


def make_icon(icon: Icon, color: str) -> QIcon:
    """El icono en varios tamaños, con `color` en lugar de `currentColor`."""
    source = renderer(icon, color)
    result = QIcon()
    for size in SIZES:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        source.render(painter, QRectF(0, 0, size, size))
        painter.end()
        result.addPixmap(pixmap)
    return result
