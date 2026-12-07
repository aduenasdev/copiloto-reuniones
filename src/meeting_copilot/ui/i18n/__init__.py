"""Idiomas del panel (ADR 0008): cada módulo con una constante `TEXTS` es un idioma.

No hay ninguna lista que mantener: `discover` recorre los módulos del paquete y registra cada
`TEXTS` con el nombre del módulo, que es el código del idioma (`en`, `es`).
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Iterable, Mapping, Sequence

from meeting_copilot.core.model import SYSTEM_LANGUAGE
from meeting_copilot.ui.i18n.texts import Texts

DEFAULT = "en"


def discover(paths: Iterable[str] = __path__, package: str = __name__) -> dict[str, Texts]:
    """Idiomas de los módulos de `package`, por su código, en orden alfabético."""
    found: dict[str, Texts] = {}
    for info in sorted(pkgutil.iter_modules(list(paths)), key=lambda i: i.name):
        if info.ispkg:
            continue
        module = importlib.import_module(f"{package}.{info.name}")
        texts = getattr(module, "TEXTS", None)
        if isinstance(texts, Texts):
            found[info.name] = texts
    return found


LANGUAGES: Mapping[str, Texts] = discover()


def choose(
    preferred: str,
    system_languages: Sequence[str],
    languages: Mapping[str, Texts] = LANGUAGES,
) -> str:
    """Código del idioma que se usa.

    El de la configuración si existe; con «Como el sistema», el primer idioma de Windows que tenga
    módulo (`es-ES` usa `es`); si no, inglés.
    """
    if preferred != SYSTEM_LANGUAGE and preferred in languages:
        return preferred
    for tag in system_languages:
        code = tag.replace("_", "-").split("-")[0].lower()
        if code in languages:
            return code
    return DEFAULT
