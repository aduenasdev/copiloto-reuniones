"""Errores del dominio que cruzan los puertos."""

from __future__ import annotations


class AudioDeviceError(RuntimeError):
    """Un dispositivo de audio no está o no se puede abrir. El mensaje, en español, lo nombra."""


class EngineUnavailableError(RuntimeError):
    """Un motor registrado no puede cargarse aquí (por ejemplo, su modelo no está descargado).

    El mensaje dice qué falta y cómo conseguirlo, en español, y nunca lleva datos de la reunión.
    """
