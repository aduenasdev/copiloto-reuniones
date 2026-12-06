"""Lo que toda vista necesita para pintarse: textos del idioma, iconos, colores y formato local."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QLocale
from PySide6.QtGui import QIcon

from meeting_copilot.ui.i18n.texts import Texts
from meeting_copilot.ui.icons import Icon
from meeting_copilot.ui.theme import Palette

type IconFactory = Callable[[Icon], QIcon]


@dataclass(frozen=True, slots=True)
class Look:
    """Textos, iconos, paleta activa y `QLocale` del idioma, en un solo valor."""

    t: Texts
    icon: IconFactory
    palette: Callable[[], Palette]
    locale: QLocale
