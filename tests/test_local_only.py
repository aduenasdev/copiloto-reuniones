"""Barrera «100 % local»: nada sale del equipo."""

from __future__ import annotations

import ast
import importlib.util
import os
import socket
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
NETWORK_MODULES = frozenset(
    {
        "aiohttp",
        "asyncio.open_connection",
        "PySide6.QtNetwork",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebSockets",
        "ftplib",
        "grpc",
        "http.client",
        "http.server",
        "httpx",
        "huggingface_hub",
        "imaplib",
        "poplib",
        "requests",
        "smtplib",
        "socket",
        "socketserver",
        "ssl",
        "urllib.request",
        "urllib3",
        "websocket",
        "websockets",
        "xmlrpc.client",
    }
)
DYNAMIC_IMPORTERS = frozenset({"import_module", "__import__"})
# Canal local entre procesos del propio equipo (una tubería con nombre de Windows): no es red.
# Lo usa la comprobación de «una sola instancia» del panel. De `PySide6.QtNetwork` solo se aceptan
# estas dos clases, importadas por su nombre; cualquier otra cosa de ese módulo cuenta como red.
# Decidido en el ADR 0009.
LOCAL_IPC = ("PySide6.QtNetwork", frozenset({"QLocalServer", "QLocalSocket"}))
LOCAL_IPC_USERS = frozenset({"meeting_copilot.ui.single_instance"})
# Módulo de la aplicación -> librerías de red permitidas:
# - la descarga explícita de modelos (ADR 0006), con `urllib.request` y nada más;
# - el adaptador de Ollama (ADR 0012), con `http.client` y nada más, solo hacia 127.0.0.1.
# Ensanchar esta lista pide un ADR y la aprobación de Alejandro:
# `test_la_excepcion_de_red_no_se_ensancha` lo vigila.
DOWNLOAD_MODULE = "meeting_copilot.adapters.models.download"
OLLAMA_MODULE = "meeting_copilot.adapters.llm.ollama"
ALLOWED: dict[str, frozenset[str]] = {
    DOWNLOAD_MODULE: frozenset({"urllib.request"}),
    OLLAMA_MODULE: frozenset({"http.client"}),
}
# Quién puede importar el adaptador de Ollama: solo `bootstrap`.
OLLAMA_USERS = frozenset({"meeting_copilot.bootstrap"})
# Quién puede importar el módulo de descarga: solo la orden `just modelos`.
DOWNLOAD_USERS = frozenset({"meeting_copilot.adapters.models.cli"})


def imported_names(node: ast.AST) -> list[str]:
    """Nombres que importa un nodo: import, from … import o importación dinámica literal."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
        return [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
    if isinstance(node, ast.Call) and node.args:
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        first = node.args[0]
        if name in DYNAMIC_IMPORTERS and isinstance(first, ast.Constant):
            return [str(first.value)]
    return []


def is_local_ipc(node: ast.AST) -> bool:
    """`from PySide6.QtNetwork import QLocalServer, QLocalSocket`, y nada más de ese módulo."""
    module, names = LOCAL_IPC
    return (
        isinstance(node, ast.ImportFrom)
        and node.level == 0
        and node.module == module
        and all(alias.name in names for alias in node.names)
    )


def network_imports(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if is_local_ipc(node):
            continue
        for name in imported_names(node):
            found.update(m for m in NETWORK_MODULES if name == m or name.startswith(f"{m}."))
    return found


def test_detecta_importaciones_de_red() -> None:
    source = "import requests\nfrom urllib import request\nimport json\nfrom . import socket\n"
    assert network_imports(source) == {"requests", "urllib.request"}


def test_canal_local_de_qt_si_y_red_de_qt_no() -> None:
    assert network_imports("from PySide6.QtNetwork import QLocalServer, QLocalSocket\n") == set()
    for source in (
        "from PySide6.QtNetwork import QLocalServer, QTcpSocket\n",
        "from PySide6.QtNetwork import *\n",
        "import PySide6.QtNetwork\n",
        "from PySide6 import QtNetwork\n",
        "from PySide6.QtNetwork import QNetworkAccessManager\n",
    ):
        assert network_imports(source) == {"PySide6.QtNetwork"}, source


def test_detecta_importaciones_dinamicas_y_asyncio() -> None:
    source = (
        "import importlib\n"
        "importlib.import_module('httpx')\n"
        "__import__('ssl')\n"
        "from asyncio import open_connection\n"
        "importlib.import_module(nombre)\n"
        "print('requests')\n"
    )
    assert network_imports(source) == {"httpx", "ssl", "asyncio.open_connection"}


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


def resolve_from(module: str, node: ast.ImportFrom, *, is_package: bool) -> str:
    """Módulo absoluto de un `from … import`, también si es relativo (`from .download import x`)."""
    if node.level == 0:
        return node.module or ""
    parts = module.split(".") if is_package else module.split(".")[:-1]
    base = parts[: len(parts) - (node.level - 1)]
    return ".".join([*base, node.module] if node.module else base)


def imports_module(source: str, module: str, target: str, *, is_package: bool = False) -> bool:
    """Si `source` (el módulo `module`) importa `target`: absoluto, relativo o dinámico literal."""
    package, _, name = target.rpartition(".")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import) and any(a.name == target for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom):
            origin = resolve_from(module, node, is_package=is_package)
            if origin == target or (origin == package and name in {a.name for a in node.names}):
                return True
        elif any(n == target for n in imported_names(node) if not isinstance(node, ast.Import)):
            return True
    return False


def importers_of(target: str) -> set[str]:
    """Módulos de la aplicación que importan `target`, de cualquier forma que se pueda ver."""
    found: set[str] = set()
    for path in sorted(SRC.rglob("*.py")):
        module = ".".join(path.relative_to(SRC).with_suffix("").parts)
        is_package = path.name == "__init__.py"
        if is_package:
            module = module.removesuffix(".__init__")
        if imports_module(path.read_text(encoding="utf-8"), module, target, is_package=is_package):
            found.add(module)
    return found


@pytest.mark.parametrize(
    "source",
    [
        "import meeting_copilot.adapters.models.download\n",
        "from meeting_copilot.adapters.models import download\n",
        "from meeting_copilot.adapters.models.download import download\n",
        "from .download import download\n",
        "from . import download\n",
        "from ..models import download\n",
        "import importlib\nimportlib.import_module('meeting_copilot.adapters.models.download')\n",
    ],
)
def test_detecta_importaciones_del_modulo_de_descarga(source: str) -> None:
    assert imports_module(source, "meeting_copilot.adapters.models.otro", DOWNLOAD_MODULE)


def test_no_confunde_otros_modulos() -> None:
    module = "meeting_copilot.adapters.models.otro"
    assert not imports_module("from . import store\n", module, DOWNLOAD_MODULE)
    assert not imports_module("from ..asr import download\n", module, DOWNLOAD_MODULE)
    package = "meeting_copilot.adapters"
    source = "from .models import download\n"
    assert imports_module(source, package, DOWNLOAD_MODULE, is_package=True)


def test_el_canal_local_solo_lo_usa_una_sola_instancia() -> None:
    module, names = LOCAL_IPC
    assert (module, names) == ("PySide6.QtNetwork", frozenset({"QLocalServer", "QLocalSocket"}))
    assert importers_of(module) == LOCAL_IPC_USERS


def test_la_excepcion_de_red_no_se_ensancha() -> None:
    assert {
        DOWNLOAD_MODULE: frozenset({"urllib.request"}),
        OLLAMA_MODULE: frozenset({"http.client"}),
    } == ALLOWED
    source = (
        (SRC / Path(*DOWNLOAD_MODULE.split("."))).with_suffix(".py").read_text(encoding="utf-8")
    )
    assert network_imports(source) == {"urllib.request"}
    assert importers_of(DOWNLOAD_MODULE) == DOWNLOAD_USERS


def test_detecta_quien_importa_un_modulo() -> None:
    assert "meeting_copilot.adapters.models.cli" in importers_of(DOWNLOAD_MODULE)
    assert importers_of("meeting_copilot.no.existe") == set()


# ------------------------------------------------- código nativo de onnxruntime (ADR 0010)

NATIVE_SUFFIXES = frozenset({".dll", ".pyd", ".so", ".exe"})
NETWORK_CLIENTS = (
    "winhttp.dll",
    "wininet.dll",
    "ws2_32.dll",
    "libcurl",
    "curl_easy",
    "mbedtls",
    "openssl",
)
"""Bibliotecas con las que un binario podría abrir conexiones por su cuenta."""
ONE_DS = ("@events@applications@microsoft", "events.data.microsoft.com")
"""Rastros de 1DS, la telemetría de Microsoft que envía por HTTPS desde el propio proceso."""


def native_network(data: bytes) -> set[str]:
    """Clientes de red o rastros de 1DS en un binario, en ASCII o UTF-16, sin mayúsculas."""
    low = data.lower()
    return {
        marker
        for marker in (*NETWORK_CLIENTS, *ONE_DS)
        if marker.encode() in low or marker.encode("utf-16-le") in low
    }


def onnxruntime_binaries() -> list[Path]:
    spec = importlib.util.find_spec("onnxruntime")
    assert spec is not None
    assert spec.origin is not None
    folder = Path(spec.origin).parent
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in NATIVE_SUFFIXES)


def test_onnxruntime_sin_cliente_de_red() -> None:
    binaries = onnxruntime_binaries()
    assert binaries, "no se encontró el código nativo de onnxruntime: la barrera no puede mirar"
    found = {p.name: bad for p in binaries if (bad := native_network(p.read_bytes()))}
    assert found == {}, f"onnxruntime trae un cliente de red o 1DS (ADR 0010): {found}"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"\x00KERNEL32.dll\x00WINHTTP.dll\x00", {"winhttp.dll"}),
        (
            "https://mobile.events.data.microsoft.com".encode("utf-16-le"),
            {"events.data.microsoft.com"},
        ),
        (b".?AVLogManagerImpl@events@applications@Microsoft@@", {"@events@applications@microsoft"}),
        (b"curl_easy_perform\x00mbedtls_ssl_write", {"curl_easy", "mbedtls"}),
        (b"\x00KERNEL32.dll\x00WindowsTelemetry\x00TraceLogging", set[str]()),
    ],
)
def test_detecta_clientes_de_red_en_un_binario(data: bytes, expected: set[str]) -> None:
    assert native_network(data) == expected


# ------------------------------------------------- onnx-asr sin su descarga (ADR 0011)

FORBIDDEN_PACKAGES = frozenset({"huggingface_hub"})
"""Librerías de red que no deben estar instaladas: con ellas, onnx-asr podría descargar."""


def installed(names: frozenset[str], find: Callable[[str], object | None]) -> set[str]:
    return {name for name in names if find(name) is not None}


def test_huggingface_hub_no_esta_instalado() -> None:
    found = installed(FORBIDDEN_PACKAGES, importlib.util.find_spec)
    assert found == set(), f"{sorted(found)} instalado: onnx-asr podría descargar (ADR 0011)"


def test_detecta_un_paquete_prohibido_instalado() -> None:
    fake = {"huggingface_hub": object()}
    assert installed(FORBIDDEN_PACKAGES, fake.get) == {"huggingface_hub"}
    nothing: dict[str, object] = {}
    assert installed(FORBIDDEN_PACKAGES, nothing.get) == set()


def test_bootstrap_pone_hf_hub_offline() -> None:
    # En un proceso aparte y sin la variable: así se ve que la pone `bootstrap` y no otro.
    code = (
        "import os; os.environ.pop('HF_HUB_OFFLINE', None); "
        "import meeting_copilot.bootstrap; print(os.environ.get('HF_HUB_OFFLINE'))"
    )
    env = {k: v for k, v in os.environ.items() if k != "HF_HUB_OFFLINE"}
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "1"


# ------------------------------------------------- adaptador de Ollama (ADR 0012)


def module_source(module: str) -> str:
    return (SRC / Path(*module.split("."))).with_suffix(".py").read_text(encoding="utf-8")


def test_ollama_solo_http_client_y_solo_lo_importa_bootstrap() -> None:
    assert network_imports(module_source(OLLAMA_MODULE)) == {"http.client"}
    assert importers_of(OLLAMA_MODULE) == OLLAMA_USERS


def test_ollama_solo_conecta_con_el_propio_equipo() -> None:
    # Cada conexión se abre con la constante HOST, que es 127.0.0.1; nunca con otro valor.
    tree = ast.parse(module_source(OLLAMA_MODULE))
    hosts = {
        node.value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "HOST" for t in node.targets)
        and isinstance(node.value, ast.Constant)
    }
    assert hosts == {"127.0.0.1"}
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "HTTPConnection"
    ]
    assert calls
    assert all(isinstance(c.args[0], ast.Name) and c.args[0].id == "HOST" for c in calls)
