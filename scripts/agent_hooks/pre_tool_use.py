"""Gancho PreToolUse de Claude Code: claves, órdenes prohibidas, secretos y configuración.

Salida: código 0 deja pasar; código 2 bloquea y el texto de stderr llega al agente. Para pedir
confirmación a la persona imprime JSON con ``permissionDecision: "ask"`` y sale con 0.
La barrera falla cerrada: si no puede comprobar algo, bloquea.

Límite conocido: las órdenes se analizan como texto (comillas, heredocs, opciones globales y
órdenes anidadas). Una variable o un alias que esconda el programa puede esquivar el análisis. Por
eso la última barrera es la revisión de una persona (ADR 0004).
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any, cast

BLOCK = 2
KEYS_DIR = "claves-fuera-repos"
PATH_FIELDS = ("file_path", "notebook_path", "relative_path", "path", "pattern", "glob")
COMMAND_FIELDS = ("command",)
WRITE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash", "PowerShell"})
READ_TOOLS = frozenset({"Read", "Grep", "Glob"})
CONTENT_FIELDS = {
    "Write": "content",
    "Edit": "new_string",
    "NotebookEdit": "new_source",
    "Bash": "command",
    "PowerShell": "command",
}
PROTECTED = (
    ".pre-commit-config.yaml",
    ".gitleaks.toml",
    ".importlinter",
    "justfile",
    "pyproject.toml",
    "uv.lock",
    "AGENTS.md",
    "CLAUDE.md",
    ".claude/",
    ".agents/workflows/",
    ".gemini/settings.json",
    ".mcp.json",
    ".git/hooks/",
    "openspec/config.yaml",
    "scripts/check_commit_msg.py",
    "scripts/agent_hooks/",
)
# Indicios de que una orden escribe, mueve o borra ficheros.
WRITERS = re.compile(
    r">|\bsed\s+-i|\btee\b|\bmv\b|\bcp\b|\brm\b|\btruncate\b|\bchmod\b|\bln\b|"
    r"\b(?:Set|Add|Clear)-Content\b|\bOut-File\b|\b(?:Remove|Move|Copy|New|Rename)-Item\b",
    re.IGNORECASE,
)

# Lo mínimo que gitleaks necesita para reconocer un secreto: un token largo sin espacios o una
# palabra clave de sus reglas genéricas. Sin ninguna de las dos cosas no se le llama.
SECRET_HINT = re.compile(
    r"[A-Za-z0-9_\-+/=]{20,}|key|token|secret|passw|pwd|auth|bearer|credential|private",
    re.IGNORECASE,
)

Result = tuple[int, str, str]  # (código, stdout, stderr)

# ---------------------------------------------------------------- análisis de órdenes

HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.DOTALL)
SEPARATOR_CHARS = frozenset(";&|()")
ENV_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")
WRAPPERS = frozenset({"env", "command", "exec", "nohup", "time", "sudo", "builtin", "xargs"})
# Opciones de los envoltorios que llevan valor en la palabra siguiente.
WRAPPER_FLAGS_WITH_VALUE = {
    "env": frozenset({"-u", "--unset", "-C", "--chdir"}),
    "sudo": frozenset({"-u", "-g", "-D", "-h", "-p", "-C", "-r", "-t", "-U", "--user", "--group"}),
    "xargs": frozenset({"-I", "-n", "-L", "-P", "-d", "-E", "-s", "-a"}),
    "time": frozenset({"-o", "-f", "--output", "--format"}),
}
POSIX_SHELLS = frozenset({"sh", "bash", "zsh", "dash"})
POWERSHELLS = frozenset({"pwsh", "powershell"})
POWERSHELL_FLAGS_WITH_VALUE = frozenset(
    {"-executionpolicy", "-ep", "-ex", "-workingdirectory", "-wd", "-windowstyle", "-w"}
    | {"-configurationname", "-inputformat", "-if", "-outputformat", "-of", "-settingsfile"}
)
RUNNERS = frozenset({"uvx", "npx", "pipx"})
RUNNER_FLAGS_WITH_VALUE = frozenset({"--with", "--from", "--python", "-p", "--package"})
GIT_GLOBAL_WITH_VALUE = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
)
# git acepta cualquier prefijo único de una opción larga: (opción, longitud mínima sin ambigüedad).
GIT_PUSH_LONG = (
    ("--force", 5, "forzar un push"),
    ("--mirror", 4, "forzar un push"),
    ("--delete", 4, "borrar ramas remotas"),
    ("--prune", 5, "borrar ramas remotas"),
    ("--no-verify", 6, "saltarse los ganchos de git"),
)
GIT_COMMIT_SHORT_WITH_VALUE = frozenset("mFCct")  # -S solo admite el valor pegado
GIT_COMMIT_LONG_WITH_VALUE = frozenset(
    {"--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author"}
    | {"--date", "--fixup", "--squash", "--cleanup", "--trailer"}
)
GH_GLOBAL_WITH_VALUE = frozenset({"-R", "--repo", "--hostname"})
HOOK_SKIP_VARIABLES = re.compile(r"^(?:SKIP|PREK_\w+|PRE_COMMIT\w*)$", re.IGNORECASE)
ENV_SETTERS = frozenset({"export", "set", "setx", "declare", "typeset"})
MAX_DEPTH = 3
# Si la orden no se puede analizar (comillas sin cerrar), se busca a lo bruto.
FALLBACK = (
    (re.compile(r"\bgh\b.*\bpr\s+merge\b"), "fusionar un PR"),
    (re.compile(r"\bgit\b.*\bpush\b.*\s(?:--force|-f|--mirror)\b"), "forzar un push"),
    (re.compile(r"--no-verify\b"), "saltarse los ganchos de git"),
)


def split_commands(command: str, powershell: bool = False) -> list[list[str]] | None:
    """Parte una orden en órdenes simples (listas de palabras). None si no se puede analizar."""
    text = HEREDOC.sub(r"\3", command).replace("\r", "")
    text = re.sub(r"[\\`]\n", " ", text)  # continuaciones de línea de bash y de PowerShell
    if powershell:
        text = text.replace("\\", "/")  # en PowerShell la barra invertida no escapa nada
    text = text.replace("\n", " ; ")
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return None
    commands: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        if token and set(token) <= SEPARATOR_CHARS:
            if current:
                commands.append(current)
            current = []
        else:
            current.append(token)
    if current:
        commands.append(current)
    return commands


def program_name(token: str) -> str:
    name = token.strip("`'\"$").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name.removesuffix(".exe")


def long_option(flag: str, full: str, minimum: int) -> bool:
    """``flag`` es ``full`` o un prefijo suyo que git aceptaría (al menos ``minimum`` letras)."""
    return flag.startswith("--") and len(flag) >= minimum and full.startswith(flag)


def unwrap(argv: list[str]) -> tuple[list[str], str | None, list[str], list[str]]:
    """Quita asignaciones de entorno y envoltorios.

    Devuelve (variables, programa, argumentos, órdenes anidadas de ``env -S``).
    """
    variables: list[str] = []
    nested: list[str] = []
    i = 0
    while i < len(argv):
        token = argv[i]
        assignment = ENV_ASSIGNMENT.match(token)
        name = program_name(token)
        if assignment:
            variables.append(assignment.group(1))
            i += 1
        elif name in WRAPPERS:
            takes_value = WRAPPER_FLAGS_WITH_VALUE.get(name, frozenset())
            i += 1
            while i < len(argv) and argv[i].startswith("-"):
                flag = argv[i]
                if name == "env" and flag in {"-S", "--split-string"} and i + 1 < len(argv):
                    nested.append(argv[i + 1])
                    i += 2
                    continue
                if name == "env" and flag.startswith("--split-string="):
                    nested.append(flag.split("=", 1)[1])
                i += 2 if flag in takes_value else 1
        elif name in RUNNERS or (name == "uv" and i + 1 < len(argv) and argv[i + 1] == "run"):
            i += 2 if name == "uv" else 1
            while i < len(argv) and argv[i].startswith("-"):
                i += 2 if argv[i] in RUNNER_FLAGS_WITH_VALUE else 1
        else:
            return variables, name, argv[i + 1 :], nested
    return variables, None, [], nested


def git_violation(args: list[str]) -> str | None:
    configs: list[str] = []
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] in GIT_GLOBAL_WITH_VALUE:
            if args[i] in {"-c", "--config-env"} and i + 1 < len(args):
                configs.append(args[i + 1])
            i += 2
        else:
            if args[i].startswith(("-c", "--config-env=")):
                configs.append(args[i].split("=", 1)[-1] if "=" in args[i] else args[i][2:])
            i += 1
    if any(c.lower().startswith("core.hookspath") for c in configs):
        return "desactivar los ganchos de git"
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1 :]
    if sub == "config" and any(a.lower() == "core.hookspath" for a in rest):
        return "desactivar los ganchos de git"
    if sub == "push":
        return push_violation(rest)
    if sub == "commit":
        return commit_violation(rest)
    return None


def push_arg_violation(arg: str) -> str | None:
    """Un argumento de ``git push`` que fuerza, borra ramas remotas o salta los ganchos."""
    flag = arg.split("=", 1)[0]
    for full, minimum, action in GIT_PUSH_LONG:
        if long_option(flag, full, minimum):
            return action
    forces = (
        flag.startswith("--force")
        or (re.fullmatch(r"-[a-zA-Z]+", arg) is not None and "f" in arg)
        or arg.startswith("+")
        or ":+" in arg
    )
    deletes = (re.fullmatch(r"-[a-zA-Z]+", arg) is not None and "d" in arg) or (
        arg.startswith(":") and len(arg) > 1
    )
    if forces:
        return "forzar un push"
    return "borrar ramas remotas" if deletes else None


def push_violation(rest: list[str]) -> str | None:
    return next(filter(None, map(push_arg_violation, rest)), None)


def commit_violation(rest: list[str]) -> str | None:
    i = 0
    while i < len(rest):
        arg = rest[i]
        if arg == "--":
            break
        if long_option(arg.split("=", 1)[0], "--no-verify", 6):
            return "saltarse los ganchos de git"
        if arg.startswith("--"):
            takes_value = "=" not in arg and any(
                len(arg) >= 4 and full.startswith(arg) for full in GIT_COMMIT_LONG_WITH_VALUE
            )
            i += 2 if takes_value else 1
            continue
        if arg.startswith("-") and len(arg) > 1:
            for position, letter in enumerate(arg[1:], start=1):
                if letter == "n":
                    return "saltarse los ganchos de git"
                if letter == "S":
                    break  # lo que sigue es el id de la clave, pegado
                if letter in GIT_COMMIT_SHORT_WITH_VALUE:
                    if position == len(arg) - 1:
                        i += 1  # el valor es la palabra siguiente
                    break
        i += 1
    return None


def gh_violation(args: list[str]) -> str | None:
    words: list[str] = []
    method = ""
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in GH_GLOBAL_WITH_VALUE:
            i += 2
            continue
        if arg in {"-X", "--method"} and i + 1 < len(args):
            method = args[i + 1]
            i += 2
            continue
        if arg.startswith("--method="):
            method = arg.split("=", 1)[1]
        elif arg.startswith("-X") and len(arg) > 2:
            method = arg[2:]
        elif not arg.startswith("-"):
            words.append(arg)
        i += 1
    if words[:2] == ["pr", "merge"]:
        return "fusionar un PR: fusiona Alejandro, en otra sesión"
    if words[:2] == ["repo", "delete"]:
        return "borrar el repositorio"
    if words[:1] == ["api"]:
        if any(re.search(r"(?:^|/)pulls/\d+/merge/?$", w) for w in words) or any(
            "mergepullrequest" in a.lower() for a in args
        ):
            return "fusionar un PR por la API: fusiona Alejandro, en otra sesión"
        if method.upper() == "DELETE":
            return "borrar algo de GitHub por la API"
    return None


def posix_shell_command(args: list[str]) -> str | None:
    """``bash -c``, ``bash -lc``, ``sh -ec``…: la orden es la palabra que sigue a la ``c``."""
    for position, arg in enumerate(args):
        if not arg.startswith("-"):
            return None  # un script, no una orden
        if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", arg) and position + 1 < len(args):
            return args[position + 1]
    return None


def powershell_command(args: list[str]) -> str | None:
    """``-Command``, cualquier prefijo suyo, ``-CommandWithArgs`` o la primera palabra suelta."""
    i = 0
    while i < len(args):
        low = args[i].lower()
        if not low.startswith("-"):
            return " ".join(args[i:])  # sin opción, PowerShell lo toma como -Command
        if len(low) >= 2 and ("-command".startswith(low) or low in {"-commandwithargs", "-cwa"}):
            return " ".join(args[i + 1 :])
        if low in {"-file", "-f"}:
            return None
        i += 2 if low in POWERSHELL_FLAGS_WITH_VALUE else 1
    return None


def encoded_powershell(args: list[str]) -> bool:
    """``-EncodedCommand`` (o ``-e``, ``-ec``): una orden en base64 que nadie puede revisar."""
    return any(
        a.lower() in {"-e", "-ec"} or (len(a) >= 3 and "-encodedcommand".startswith(a.lower()))
        for a in args
    )


def nested_commands(name: str, args: list[str]) -> Iterable[str]:
    """Órdenes escritas dentro de otra: ``sh -c "…"``, ``powershell -Command "…"``, ``eval``."""
    command: str | None = None
    if name == "eval":
        command = " ".join(args)
    elif name in POSIX_SHELLS:
        command = posix_shell_command(args)
    elif name in POWERSHELLS:
        command = powershell_command(args)
    elif name == "cmd":
        position = next((n for n, a in enumerate(args) if a.lower() in {"/c", "/k", "/r"}), None)
        command = " ".join(args[position + 1 :]) if position is not None else None
    if command:
        yield command


def sets_skip_variable(argv: list[str]) -> bool:
    """``export SKIP=…``, ``setx SKIP …`` o ``$env:SKIP = …``: desactivan ganchos de prek."""
    first = argv[0]
    if first.lower().startswith("$env:"):
        return bool(HOOK_SKIP_VARIABLES.match(first[5:].split("=", 1)[0]))
    if program_name(first) in ENV_SETTERS:
        return any(HOOK_SKIP_VARIABLES.match(arg.split("=", 1)[0]) for arg in argv[1:])
    return False


def simple_violation(name: str, args: list[str]) -> str | None:
    """Lo prohibido de una orden simple, sin mirar órdenes anidadas."""
    if name == "git":
        return git_violation(args)
    if name == "gh":
        return gh_violation(args)
    if name in {"prek", "pre-commit"} and "uninstall" in args:
        return "quitar los ganchos de git"
    if name in POWERSHELLS and encoded_powershell(args):
        return "ejecutar una orden codificada, que no se puede revisar"
    return None


def forbidden_command(command: str, depth: int = 0, powershell: bool = False) -> str | None:
    """Devuelve qué intenta hacer la orden si está prohibida para los agentes."""
    commands = split_commands(command, powershell)
    if commands is None:
        return next((action for pattern, action in FALLBACK if pattern.search(command)), None)
    for argv in commands:
        variables, name, args, nested = unwrap(argv)
        if sets_skip_variable(argv) or any(HOOK_SKIP_VARIABLES.match(v) for v in variables):
            return "saltarse los ganchos de git"
        action = simple_violation(name, args) if name else None
        if not action and depth < MAX_DEPTH:
            inner: list[str] = list(nested)
            if name:
                inner.extend(nested_commands(name, args))
            in_powershell = name in POWERSHELLS
            action = next(
                filter(None, (forbidden_command(c, depth + 1, in_powershell) for c in inner)),
                None,
            )
        if action:
            return action
    return None


# ---------------------------------------------------------------- rutas y contenido


def mentions_keys(value: str) -> bool:
    """La carpeta de claves, escrita tal cual, troceada con comillas o con comodines."""
    text = value.lower().replace("\\", "/")
    compact = re.sub(r"[\s'\"+`]", "", text)
    if KEYS_DIR in text or KEYS_DIR in compact:
        return True
    for segment in re.split(r"[/\s'\"=:;|&()<>,]+", text):
        literal = re.sub(r"[*?\[\]]", "", segment)
        if literal != segment and len(literal) >= 3 and fnmatch.fnmatchcase(KEYS_DIR, segment):
            return True
    return False


def touches_keys(tool_input: dict[str, Any]) -> bool:
    """Una ruta, un patrón o una orden que apunta a la carpeta de claves."""
    fields = (*PATH_FIELDS, *COMMAND_FIELDS)
    return any(mentions_keys(str(tool_input.get(field, ""))) for field in fields)


def all_strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in cast(dict[str, Any], value).values():
            yield from all_strings(item)
    elif isinstance(value, list):
        for item in cast(list[Any], value):
            yield from all_strings(item)


def content_to_scan(tool: str, tool_input: dict[str, Any]) -> str:
    """Lo que el agente va a escribir o ejecutar. Para herramientas desconocidas, todo el texto."""
    if tool in CONTENT_FIELDS:
        return str(tool_input.get(CONTENT_FIELDS[tool], ""))
    if tool == "MultiEdit":
        edits = cast(list[Any], tool_input.get("edits") or [])
        return "\n".join(
            str(cast(dict[str, Any], edit).get("new_string", ""))
            for edit in edits
            if isinstance(edit, dict)
        )
    if tool in READ_TOOLS:
        return ""
    return "\n".join(all_strings(tool_input))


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


def protected_in_command(command: str) -> str | None:
    """Fichero de las barreras al que una orden parece escribir. Es un indicio, no una prueba."""
    if not WRITERS.search(command):
        return None
    normalized = command.replace("\\", "/")
    return next((entry for entry in PROTECTED if entry.rstrip("/") in normalized), None)


def scan_secrets(text: str) -> str | None:
    """Devuelve el motivo para bloquear, o None si no hay nada."""
    exe = shutil.which("gitleaks")
    if exe is None:
        return (
            "No se encuentra gitleaks. Sin buscar secretos no se escribe ni se ejecuta nada "
            "(la barrera falla cerrada). Instálalo o añádelo al PATH."
        )
    if not SECRET_HINT.search(text):
        return None  # nada que gitleaks pudiera reconocer; arrancarlo cuesta segundos en Windows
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


# ---------------------------------------------------------------- decisión


def blocking_reason(tool: str, tool_input: dict[str, Any]) -> str | None:
    """Claves, órdenes prohibidas y secretos, en ese orden. None si nada bloquea."""
    if touches_keys(tool_input):
        return (
            f"Acceso bloqueado: nada dentro de «{KEYS_DIR}» se lee, se busca, "
            "se ejecuta ni se modifica."
        )
    if tool in SHELL_TOOLS:
        action = forbidden_command(
            str(tool_input.get("command", "")), powershell=tool == "PowerShell"
        )
        if action:
            return f"Orden prohibida para los agentes: {action}."
    text = content_to_scan(tool, tool_input)
    return scan_secrets(text) if text.strip() else None


def protected_target(tool: str, tool_input: dict[str, Any], project: Path) -> str | None:
    if tool in SHELL_TOOLS:
        return protected_in_command(str(tool_input.get("command", "")))
    if tool in READ_TOOLS:
        return None
    for field in ("file_path", "notebook_path", "relative_path"):
        target = tool_input.get(field)
        relative = relative_to_project(str(target), project) if target else None
        if relative and is_protected(relative):
            return relative
    return None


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
    target = protected_target(tool, tool_input, project)
    if target:
        return 0, ask(target), ""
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
