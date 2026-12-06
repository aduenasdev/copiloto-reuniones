"""Gancho Stop de Claude Code: ``just check`` antes de dar una tarea por terminada.

Solo comprueba si hay cambios sin confirmar fuera de ``docs/`` y de los ``.md`` de la raíz
(código, pruebas, scripts, configuración de las comprobaciones o specs). Si falla,
devuelve el final de la salida con código 2 y el agente sigue trabajando. Si el agente ya está
continuando por un bloqueo anterior (``stop_hook_active``), le deja terminar para evitar un bucle.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

BLOCK = 2
IGNORED_DIRS = ("docs/",)
TAIL_LINES = 40
CHECK_TIMEOUT = 540

Runner = Callable[[list[str], Path], tuple[int, str]]


def changed_paths(porcelain: str) -> list[str]:
    paths: list[str] = []
    for line in porcelain.splitlines():
        if len(line) <= 3:
            continue
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        paths.append(path.strip('"'))
    return paths


def needs_check(porcelain: str) -> bool:
    """Cualquier cambio salvo documentación pura (``docs/`` o un ``.md`` en la raíz)."""
    return any(
        not (path.startswith(IGNORED_DIRS) or ("/" not in path and path.endswith(".md")))
        for path in changed_paths(porcelain)
    )


def default_runner(command: list[str], cwd: Path) -> tuple[int, str]:
    exe = shutil.which(command[0])
    if exe is None:
        return 127, f"No se encuentra «{command[0]}» en el PATH."
    try:
        result = subprocess.run(
            [exe, *command[1:]],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CHECK_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return 124, f"«{' '.join(command)}» ha superado {CHECK_TIMEOUT} s."
    return result.returncode, result.stdout + result.stderr


def main(raw: str, project: Path, runner: Runner = default_runner) -> tuple[int, str]:
    try:
        event = json.loads(raw or "{}")
    except json.JSONDecodeError:
        event = {}
    payload = cast(dict[str, Any], event) if isinstance(event, dict) else {}
    if payload.get("stop_hook_active"):
        return 0, ""

    code, porcelain = runner(["git", "status", "--porcelain", "--untracked-files=all"], project)
    if code != 0:
        return (
            BLOCK,
            f"No se pudo leer el estado de git; se bloquea por seguridad:\n{porcelain[-2000:]}",
        )
    if not needs_check(porcelain):
        return 0, ""

    code, output = runner(["just", "check"], project)
    if code == 0:
        return 0, ""
    tail = "\n".join(output.strip().splitlines()[-TAIL_LINES:])
    return BLOCK, f"`just check` falla (código {code}). Corrígelo antes de terminar:\n{tail}"


def run() -> int:
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
    code, message = main(sys.stdin.buffer.read().decode("utf-8"), project)
    if message:
        sys.stderr.buffer.write((message + "\n").encode("utf-8"))
    return code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(run())
