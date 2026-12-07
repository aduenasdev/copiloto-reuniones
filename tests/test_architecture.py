"""Contratos de arquitectura (spec `arquitectura`, ADR 0005).

- Librerías externas: `core` solo importa la librería estándar, numpy y el propio `core`;
  PySide6 solo en `ui`; onnxruntime solo en `adapters`. import-linter no ve los paquetes que no
  están instalados: va aquí.
- Entre paquetes: `.importlinter`. Aquí se comprueba que rompe con una importación prohibida.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "meeting_copilot"
CORE_EXTERNAL_ALLOWED = frozenset({"numpy"})
QT_MODULES = frozenset({"PySide6", "shiboken6"})
ADAPTER_ONLY = frozenset({"onnxruntime"})
"""Librerías de los motores: solo las importan los adaptadores (spec `deteccion-de-voz`)."""
SINGLE_USER = {"onnx_asr": frozenset({"meeting_copilot.adapters.asr.parakeet"})}
"""Librerías que solo importa un módulo. onnx-asr trae una descarga de Hugging Face (ADR 0011)."""


def module_name(path: Path) -> str:
    parts = path.relative_to(PACKAGE.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def imports(source: str, module: str, *, is_package: bool = False) -> set[str]:
    """Módulos que importa `module`, con las importaciones relativas ya resueltas."""
    package = module if is_package else module.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base = node.module or ""
            else:
                parts = package.split(".")
                parts = parts[: len(parts) - (node.level - 1)]
                base = ".".join([*parts, *([node.module] if node.module else [])])
            if node.module:
                found.add(base)
            else:
                # `from . import x` o `from .. import app`: lo importado son submódulos.
                found.update(f"{base}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call) and node.args:
            # importlib.import_module("x") o __import__("x") con el nombre escrito en el código.
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            first = node.args[0]
            if name in {"import_module", "__import__"} and isinstance(first, ast.Constant):
                found.add(str(first.value))
    return found


def core_violations(source: str, module: str, *, is_package: bool = False) -> set[str]:
    bad: set[str] = set()
    for name in imports(source, module, is_package=is_package):
        top = name.split(".")[0]
        internal_core = name == "meeting_copilot.core" or name.startswith("meeting_copilot.core.")
        if internal_core or top in sys.stdlib_module_names or top in CORE_EXTERNAL_ALLOWED:
            continue
        bad.add(name)
    return bad


def qt_violations(source: str, module: str) -> set[str]:
    if module == "meeting_copilot.ui" or module.startswith("meeting_copilot.ui."):
        return set()
    return {name for name in imports(source, module) if name.split(".")[0] in QT_MODULES}


def adapter_only_violations(source: str, module: str) -> set[str]:
    if module.startswith("meeting_copilot.adapters."):
        return set()
    return {name for name in imports(source, module) if name.split(".")[0] in ADAPTER_ONLY}


def single_user_violations(source: str, module: str) -> set[str]:
    return {
        name
        for name in imports(source, module)
        if (users := SINGLE_USER.get(name.split(".")[0])) is not None and module not in users
    }


def package_files() -> list[Path]:
    return sorted(PACKAGE.rglob("*.py"))


def test_architecture_core_solo_stdlib_y_numpy() -> None:
    problems = {
        module_name(path): bad
        for path in package_files()
        if module_name(path).startswith("meeting_copilot.core")
        and (
            bad := core_violations(
                path.read_text(encoding="utf-8"),
                module_name(path),
                is_package=path.name == "__init__.py",
            )
        )
    }
    assert problems == {}


def test_architecture_pyside6_solo_en_ui() -> None:
    problems = {
        module_name(path): bad
        for path in package_files()
        if (bad := qt_violations(path.read_text(encoding="utf-8"), module_name(path)))
    }
    assert problems == {}


def test_architecture_onnxruntime_solo_en_adaptadores() -> None:
    problems = {
        module_name(path): bad
        for path in package_files()
        if (bad := adapter_only_violations(path.read_text(encoding="utf-8"), module_name(path)))
    }
    assert problems == {}


def test_architecture_onnx_asr_solo_en_parakeet() -> None:
    problems = {
        module_name(path): bad
        for path in package_files()
        if (bad := single_user_violations(path.read_text(encoding="utf-8"), module_name(path)))
    }
    assert problems == {}


@pytest.mark.parametrize(
    ("module", "flagged"),
    [
        ("meeting_copilot.app.live_session", True),
        ("meeting_copilot.bootstrap", True),
        ("meeting_copilot.adapters.vad.silero", True),
        ("meeting_copilot.adapters.asr.fake", True),
        ("meeting_copilot.adapters.asr.parakeet", False),
    ],
)
def test_architecture_detecta_onnx_asr_fuera_de_parakeet(module: str, flagged: bool) -> None:
    source = "import onnx_asr\nfrom onnx_asr.loader import load_model\n"
    assert bool(single_user_violations(source, module)) is flagged


@pytest.mark.parametrize(
    ("module", "flagged"),
    [
        ("meeting_copilot.app.live_session", True),
        ("meeting_copilot.bootstrap", True),
        ("meeting_copilot.ui.panel", True),
        ("meeting_copilot.core.model", True),
        ("meeting_copilot.adapters.vad.silero", False),
    ],
)
def test_architecture_detecta_onnxruntime_fuera_de_adaptadores(module: str, flagged: bool) -> None:
    source = "import onnxruntime as ort\nfrom onnxruntime.capi import _pybind_state\n"
    assert bool(adapter_only_violations(source, module)) is flagged


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import onnx_asr\n", {"onnx_asr"}),
        ("from pyaudiowpatch import PyAudio\n", {"pyaudiowpatch"}),
        ("from meeting_copilot.adapters.asr import fake\n", {"meeting_copilot.adapters.asr"}),
        ("from .. import app\n", {"meeting_copilot.app"}),
        ("from ..adapters import vad\n", {"meeting_copilot.adapters"}),
        ("import numpy as np\nimport threading\nfrom .ports import AudioSource\n", set[str]()),
        ("from meeting_copilot.core.model import Speaker\n", set[str]()),
        ("import importlib\nimportlib.import_module('onnx_asr')\n", {"onnx_asr"}),
        ("__import__('pyaudiowpatch')\n", {"pyaudiowpatch"}),
    ],
)
def test_architecture_detecta_importaciones_del_nucleo(source: str, expected: set[str]) -> None:
    assert core_violations(source, "meeting_copilot.core.model") == expected


def test_architecture_relativa_desde_init_del_nucleo() -> None:
    assert (
        core_violations("from . import model\n", "meeting_copilot.core", is_package=True) == set()
    )
    assert core_violations("from .. import ui\n", "meeting_copilot.core", is_package=True) == {
        "meeting_copilot.ui"
    }


@pytest.mark.parametrize(
    ("module", "flagged"),
    [
        ("meeting_copilot.app.live_session", True),
        ("meeting_copilot.bootstrap", True),
        ("meeting_copilot.ui.panel", False),
        ("meeting_copilot.ui", False),
    ],
)
def test_architecture_detecta_pyside6_fuera_de_ui(module: str, flagged: bool) -> None:
    source = "from PySide6.QtWidgets import QWidget\nimport shiboken6\n"
    assert bool(qt_violations(source, module)) is flagged


# ------------------------------------------------------------------ import-linter rompe de verdad

SUBPACKAGES = [
    "core",
    "app",
    "ui",
    "adapters",
    "adapters/audio",
    "adapters/vad",
    "adapters/asr",
    "adapters/llm",
    "adapters/storage",
    "adapters/settings",
    "adapters/models",
]


def lint_imports(tmp_path: Path, offender: str, source: str) -> subprocess.CompletedProcess[str]:
    """Copia la estructura vacía del paquete, añade un módulo infractor y ejecuta import-linter."""
    package = tmp_path / "meeting_copilot"
    for sub in SUBPACKAGES:
        (package / sub).mkdir(parents=True, exist_ok=True)
        (package / sub / "__init__.py").write_text("", encoding="utf-8")
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "bootstrap.py").write_text("", encoding="utf-8")
    (package / offender).write_text(source, encoding="utf-8")
    config = tmp_path / ".importlinter"
    config.write_text((ROOT / ".importlinter").read_text(encoding="utf-8"), encoding="utf-8")
    code = "from importlinter.cli import lint_imports_command; lint_imports_command()"
    return subprocess.run(
        [sys.executable, "-c", code, "--config", str(config), "--no-cache"],
        cwd=tmp_path,
        # COLUMNS ancho: así import-linter no parte el nombre de un contrato en dos líneas.
        env={
            **os.environ,
            "PYTHONPATH": str(tmp_path),
            "PYTHONIOENCODING": "utf-8",
            "COLUMNS": "500",
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_architecture_import_linter_acepta_la_estructura(tmp_path: Path) -> None:
    result = lint_imports(tmp_path, "app/ok.py", "from meeting_copilot.core import model\n")
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    ("offender", "source", "contract"),
    [
        ("app/mal.py", "import meeting_copilot.adapters.asr\n", "Capas"),
        ("ui/mal.py", "import meeting_copilot.adapters\n", "Capas"),
        ("core/mal.py", "import meeting_copilot.app\n", "Capas"),
        ("adapters/asr/mal.py", "import meeting_copilot.app\n", "no importan los casos de uso"),
        ("adapters/asr/mal.py", "import meeting_copilot.adapters.vad\n", "independiente"),
    ],
    ids=["app-adapters", "ui-adapters", "core-app", "adapters-app", "asr-vad"],
)
def test_architecture_import_linter_rompe(
    tmp_path: Path, offender: str, source: str, contract: str
) -> None:
    result = lint_imports(tmp_path, offender, source)
    assert result.returncode != 0
    broken = [line for line in result.stdout.splitlines() if line.rstrip().endswith("BROKEN")]
    # Rompe exactamente el contrato esperado, y ningún otro.
    assert len(broken) == 1, result.stdout
    assert contract in broken[0]
