"""Banco de audio: generación de las grabaciones de prueba y evaluación de los motores."""

from __future__ import annotations

import sys


def utf8_output() -> None:
    """Salida en UTF-8: si no, Windows escribe en cp1252 por una tubería y rompe las tildes."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")
