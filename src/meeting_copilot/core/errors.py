"""Errores del dominio que cruzan los puertos.

Cada uno lleva un mensaje en español, para los logs y las órdenes de desarrollo, y un `Notice`, para
que la interfaz lo diga en su idioma (ADR 0008). Ninguno lleva datos de la reunión.
"""

from __future__ import annotations

from collections.abc import Sequence

from meeting_copilot.core.model import Notice


class _NoticeError(RuntimeError):
    def __init__(self, message: str, notice: Notice) -> None:
        super().__init__(message)
        self.notice = notice


class AudioDeviceError(_NoticeError):
    """Un dispositivo de audio no está o no se puede abrir. El mensaje lo nombra."""


class EngineUnavailableError(_NoticeError):
    """Un motor registrado no puede cargarse aquí (por ejemplo, su modelo no está descargado).

    El mensaje dice qué falta y cómo conseguirlo.
    """


class SettingsError(RuntimeError):
    """La configuración guardada no se puede leer. El mensaje dice dónde, nunca su contenido."""


class MeetingFormatError(ValueError):
    """Un fichero de reunión no tiene el formato esperado. El mensaje dice qué falta, sin texto."""


class SetupError(RuntimeError):
    """La configuración no deja empezar: falta un dispositivo o un motor. Lleva los avisos."""

    def __init__(self, notices: Sequence[Notice]) -> None:
        super().__init__(f"La configuración no deja empezar ({len(notices)} problemas).")
        self.notices = tuple(notices)
