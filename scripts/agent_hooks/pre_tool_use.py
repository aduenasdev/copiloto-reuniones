"""Gancho PreToolUse de Claude Code: claves, secretos y configuración de las barreras.

Salida: código 0 deja pasar; código 2 bloquea y el texto de stderr llega al agente. Para pedir
confirmación a la persona imprime JSON con ``permissionDecision: "ask"`` y sale con 0.
La barrera falla cerrada: si no puede comprobar algo, bloquea.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

BLOCK = 2
KEYS_DIR = "claves-fuera-repos"
PATH_FIELDS = ("file_path", "notebook_path", "path", "pattern", "glob", "command")
WRITE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
PROTECTED = (
    ".pre-commit-config.yaml",
    ".gitleaks.toml",
    ".importlinter",
    "justfile",
    "pyproject.toml",
    "uv.lock",
    "AGENTS.md",
    "CLAUDE.md",
    ".claude/settings.json",
    ".claude/agents/",
    ".agents/workflows/",
    ".gemini/settings.json",
    ".mcp.json",
    "openspec/config.yaml",
    "scripts/check_commit_msg.py",
    "scripts/agent_hooks/",
)

# Órdenes que un agente nunca ejecuta, estén donde estén dentro de una orden compuesta.
FORBIDDEN_COMMANDS = (
    (re.compile(r"\bgh\s+pr\s+merge\b"), "fusionar un PR: fusiona Alejandro, en otra sesión"),
    (re.compile(r"\bgh\s+repo\s+delete\b"), "borrar el repositorio"),
    (
        re.compile(
            r"\bgit\s+push\b[^;&|]*(?:\s(?:--force|--force-with-lease|-f)(?:\s|=|$)|\s\+[\w/])"
        ),
        "forzar un push",
    ),
    (re.compile(r"\bgit\b[^;&|]*\s--no-verify\b"), "saltarse los ganchos de git"),
    (re.compile(r"\bgit\s+commit\b[^;&|]*\s-[a-zA-Z]*n[a-zA-Z]*\b"), "saltarse los ganchos de git"),
)

Result = tuple[int, str, str]  # (código, stdout, stderr)


def forbidden_command(command: str) -> str | None:
    """Devuelve qué intenta hacer la orden si está prohibida."""
    for pattern, action in FORBIDDEN_COMMANDS:
        if pattern.search(command):
            return action
    return None


def content_to_scan(tool: str, tool_input: dict[str, Any]) -> str:
    """Lo que el agente va a escribir o ejecutar."""
    if tool == "Write":
        return str(tool_input.get("content", ""))
    if tool == "Edit":
        return str(tool_input.get("new_string", ""))
    if tool == "MultiEdit":
        edits = cast(list[Any], tool_input.get("edits") or [])
        return "\n".join(
            str(cast(dict[str, Any], edit).get("new_string", ""))
            for edit in edits
            if isinstance(edit, dict)
        )
    if tool == "NotebookEdit":
        return str(tool_input.get("new_source", ""))
    if tool == "Bash":
        return str(tool_input.get("command", ""))
    return ""


def touches_keys(tool_input: dict[str, Any]) -> bool:
    """Una ruta, un patrón o una orden que apunta a la carpeta de claves."""
    return any(KEYS_DIR in str(tool_input.get(field, "")).lower() for field in PATH_FIELDS)


def relative_to_project(path: str, project: Path) -> str | None:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = project / candidate
    try:
        return candidate.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return None


def is_protected(relative: str) -> bool:
    return any(
        relative == entry or (entry.endswith("/") and relative.startswith(entry))
        for entry in PROTECTED
    )


def scan_secrets(text: str) -> str | None:
    """Devuelve el motivo para bloquear, o None si no hay nada."""
    exe = shutil.which("gitleaks")
    if exe is None:
        return (
            "No se encuentra gitleaks. Sin buscar secretos no se escribe ni se ejecuta nada "
            "(la barrera falla cerrada). Instálalo o añádelo al PATH."
        )
    command = [exe, "stdin", "--no-banner", "--redact", "--exit-code", "1"]
    command += ["--report-format", "json", "--report-path", "-"]
    try:
        result = subprocess.run(
            command,
            input=text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"gitleaks no pudo ejecutarse ({exc}); se bloquea por seguridad."
    if result.returncode == 0:
        return None
    if result.returncode == 1:
        try:
            findings = cast(list[dict[str, Any]], json.loads(result.stdout or "[]"))
            rules = sorted({str(finding.get("RuleID", "?")) for finding in findings})
        except json.JSONDecodeError:
            rules = ["?"]
        return (
            f"gitleaks ha encontrado un posible secreto (regla: {', '.join(rules)}). "
            "No escribas ni ejecutes secretos: nombra el fichero de claves, nunca su contenido."
        )
    return f"gitleaks terminó con el código {result.returncode}; se bloquea por seguridad."


def ask(relative: str) -> str:
    decision = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": (
                f"«{relative}» es configuración de las barreras: el cambio lo confirma una persona."
            ),
        }
    }
    return json.dumps(decision, ensure_ascii=False)


def blocking_reason(tool: str, tool_input: dict[str, Any]) -> str | None:
    """Claves, órdenes prohibidas y secretos, en ese orden. None si nada bloquea."""
    if touches_keys(tool_input):
        return (
            f"Acceso bloqueado: nada dentro de «{KEYS_DIR}» se lee, se busca, "
            "se ejecuta ni se modifica."
        )
    if tool == "Bash":
        action = forbidden_command(str(tool_input.get("command", "")))
        if action:
            return f"Orden prohibida para los agentes: {action}."
    text = content_to_scan(tool, tool_input)
    return scan_secrets(text) if text.strip() else None


def main(raw: str, project: Path) -> Result:
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        return BLOCK, "", "El gancho no ha recibido un JSON válido; se bloquea por seguridad."
    if not isinstance(event, dict):
        return BLOCK, "", "El gancho no ha recibido un objeto JSON; se bloquea por seguridad."
    payload = cast(dict[str, Any], event)
    tool = str(payload.get("tool_name", ""))
    raw_input = payload.get("tool_input")
    tool_input = cast(dict[str, Any], raw_input) if isinstance(raw_input, dict) else {}

    reason = blocking_reason(tool, tool_input)
    if reason:
        return BLOCK, "", reason

    if tool in WRITE_TOOLS:
        target = tool_input.get("file_path") or tool_input.get("notebook_path")
        relative = relative_to_project(str(target), project) if target else None
        if relative and is_protected(relative):
            return 0, ask(relative), ""
    return 0, "", ""


def run() -> int:
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
    code, out, err = main(sys.stdin.buffer.read().decode("utf-8"), project)
    if out:
        sys.stdout.buffer.write((out + "\n").encode("utf-8"))
    if err:
        sys.stderr.buffer.write((err + "\n").encode("utf-8"))
    return code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(run())
