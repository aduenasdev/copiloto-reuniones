"""Barrera «100 % local»: nada sale del equipo."""

from __future__ import annotations

import ast
import socket
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
NETWORK_MODULES = frozenset(
    {
        "aiohttp",
        "ftplib",
        "http.client",
        "httpx",
        "huggingface_hub",
        "requests",
        "smtplib",
        "socket",
        "urllib.request",
        "urllib3",
        "websocket",
        "websockets",
    }
)
# Módulo de la aplicación -> librerías de red permitidas. Solo la descarga explícita de modelos
# (decisión 48) podrá entrar aquí, y con su propio cambio de OpenSpec.
ALLOWED: dict[str, frozenset[str]] = {}


def network_imports(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        else:
            continue
        for name in names:
            found.update(m for m in NETWORK_MODULES if name == m or name.startswith(f"{m}."))
    return found


def test_detecta_importaciones_de_red() -> None:
    source = "import requests\nfrom urllib import request\nimport json\nfrom . import socket\n"
    assert network_imports(source) == {"requests", "urllib.request"}


def test_la_aplicacion_no_importa_librerias_de_red() -> None:
    offenders: dict[str, list[str]] = {}
    for path in sorted(SRC.rglob("*.py")):
        module = ".".join(path.relative_to(SRC).with_suffix("").parts)
        found = network_imports(path.read_text(encoding="utf-8")) - ALLOWED.get(module, frozenset())
        if found:
            offenders[module] = sorted(found)
    assert not offenders, f"Importaciones de red en la aplicación: {offenders}"


@pytest.mark.filterwarnings("ignore:A test tried to use socket")
def test_conexion_hacia_fuera_bloqueada() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        with pytest.raises(RuntimeError, match=r"192\.0\.2\.1"):
            sock.connect(("192.0.2.1", 80))  # TEST-NET-1: nunca enrutable


def test_el_propio_equipo_esta_permitido() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
