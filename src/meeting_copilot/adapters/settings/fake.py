"""Configuración falsa: en memoria, para pruebas y para el panel sin tocar `%APPDATA%`."""

from __future__ import annotations

from meeting_copilot.core.errors import SettingsError
from meeting_copilot.core.model import Settings


class InMemorySettings:
    """Puerto `SettingsStore` en memoria. Con `broken`, `load` falla como un fichero roto."""

    def __init__(self, settings: Settings | None = None, *, broken: bool = False) -> None:
        self.settings = settings
        self.broken = broken
        self.saves = 0

    def load(self) -> Settings | None:
        if self.broken:
            msg = "La configuración en memoria está rota a propósito."
            raise SettingsError(msg)
        return self.settings

    def save(self, settings: Settings) -> None:
        self.settings = settings
        self.broken = False
        self.saves += 1
