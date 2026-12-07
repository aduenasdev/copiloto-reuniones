"""Configuración en `%APPDATA%\\meeting-copilot\\config.toml` (ADR 0007).

Solo preferencias, nunca texto de una reunión. Se lee con `tomllib` y se escribe con un escritor
propio: los valores son cadenas, un booleano y nada más.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys
import tempfile
import tomllib
from pathlib import Path

from meeting_copilot.core.errors import SettingsError
from meeting_copilot.core.model import NO_GENERATOR, Settings, ThemeChoice

logger = logging.getLogger(__name__)

APP_FOLDER = "meeting-copilot"
FILE_NAME = "config.toml"
_STRINGS = ("microphone", "output", "detector", "recognizer", "folder", "theme", "language")


def default_path() -> Path:
    """`%APPDATA%\\meeting-copilot\\config.toml`; sin `APPDATA`, en la carpeta del usuario."""
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home() / "AppData" / "Roaming"
    return root / APP_FOLDER / FILE_NAME


def documents_folder() -> Path:
    """La carpeta Documentos de Windows, también si está movida (por ejemplo, a OneDrive)."""
    if sys.platform == "win32":
        found = _known_documents()
        if found is not None:
            return found
    return Path.home() / "Documents"


def _known_documents() -> Path | None:  # pragma: no cover - depende de Windows
    import ctypes  # noqa: PLC0415 - solo en Windows
    from ctypes import wintypes  # noqa: PLC0415

    class Guid(ctypes.Structure):
        _fields_ = (
            ("data1", wintypes.DWORD),
            ("data2", wintypes.WORD),
            ("data3", wintypes.WORD),
            ("data4", ctypes.c_ubyte * 8),
        )

    # FOLDERID_Documents = {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
    folder_id = Guid(
        0xFDD39AD0,
        0x238F,
        0x46AF,
        (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7),
    )
    path = ctypes.c_wchar_p()
    try:
        result = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(folder_id), 0, None, ctypes.byref(path)
        )
        if result != 0 or path.value is None:
            return None
        return Path(path.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(path)


def quote(value: str) -> str:
    """Cadena básica de TOML: comillas, barras y caracteres de control escapados."""
    out: list[str] = []
    for char in value:
        if char in {'"', "\\"}:
            out.append("\\" + char)
        elif ord(char) < 0x20 or ord(char) == 0x7F:
            out.append(f"\\u{ord(char):04x}")
        else:
            out.append(char)
    return '"' + "".join(out) + '"'


def render(settings: Settings) -> str:
    values = {
        "microphone": settings.microphone,
        "output": settings.output,
        "detector": settings.detector,
        "recognizer": settings.recognizer,
        "folder": str(settings.folder),
        "theme": settings.theme.value,
        "language": settings.language,
        "generator": settings.generator,
    }
    lines = ["# Configuración del copiloto de reuniones. Solo preferencias."]
    lines += [f"{key} = {quote(value)}" for key, value in values.items()]
    lines.append(f"always_on_top = {'true' if settings.always_on_top else 'false'}")
    return "\n".join(lines) + "\n"


def parse(text: str) -> Settings:
    """La configuración de un TOML. Lanza `SettingsError` si falta algo o un valor es raro."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        msg = "La configuración no es un TOML válido."
        raise SettingsError(msg) from None
    strings: dict[str, str] = {}
    for key in _STRINGS:
        value = data.get(key)
        if not isinstance(value, str):
            msg = f"A la configuración le falta «{key}» o no es texto."
            raise SettingsError(msg)
        strings[key] = value
    on_top = data.get("always_on_top")
    if not isinstance(on_top, bool):
        msg = "A la configuración le falta «always_on_top» o no es verdadero o falso."
        raise SettingsError(msg)
    try:
        theme = ThemeChoice(strings["theme"])
    except ValueError:
        msg = "El tema de la configuración no es «system», «dark» ni «light»."
        raise SettingsError(msg) from None
    generator = data.get("generator", NO_GENERATOR)  # sin ella: configuración de antes del resumen
    if not isinstance(generator, str) or not generator.strip():
        msg = "El modelo de texto de la configuración no es texto."
        raise SettingsError(msg)
    if not strings["folder"].strip():
        msg = "La carpeta de la configuración está vacía."
        raise SettingsError(msg)
    return Settings(
        microphone=strings["microphone"],
        output=strings["output"],
        detector=strings["detector"],
        recognizer=strings["recognizer"],
        folder=Path(strings["folder"]),
        theme=theme,
        language=strings["language"] or "system",
        always_on_top=on_top,
        generator=generator,
    )


class TomlSettings:
    """Puerto `SettingsStore` con un fichero TOML."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_path()

    def load(self) -> Settings | None:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError) as exc:
            msg = f"No se pudo leer la configuración de {self.path} ({type(exc).__name__})."
            raise SettingsError(msg) from None
        return parse(text)

    def save(self, settings: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=".", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(render(settings))
            Path(temporary).replace(self.path)
        except BaseException:
            with contextlib.suppress(OSError):
                Path(temporary).unlink()
            raise
        logger.info("Configuración guardada en %s", self.path)
