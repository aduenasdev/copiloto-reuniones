"""Configuración común de las pruebas: la interfaz se prueba sin abrir ventanas."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
