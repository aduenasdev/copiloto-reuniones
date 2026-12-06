"""Comprueba un mensaje de commit: formato convencional y trailer OpenSpec-Change.

Lo ejecuta el gancho commit-msg de prek: ``python scripts/check_commit_msg.py <fichero>``.
El trailer solo es obligatorio en una rama ``feat|fix|chore/<id>`` cuyo cambio de OpenSpec exista.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

TYPES = (
    "feat",
    "fix",
    "docs",
    "style",
    "refactor",
    "perf",
    "test",
    "build",
    "ci",
    "chore",
    "revert",
)
HEADER = re.compile(rf"^(?:{'|'.join(TYPES)})(?:\([a-z0-9][a-z0-9-]*\))?!?: \S.*$")
BRANCH = re.compile(r"^(?:feat|fix|chore)/(?P<id>[a-z0-9][a-z0-9-]*)$")
TRAILER = re.compile(r"^OpenSpec-Change:[ \t]*(?P<id>\S+)[ \t]*$", re.MULTILINE)
EXEMPT = (
    re.compile(r"^Merge "),
    re.compile(r'^Revert "'),
    re.compile(r"^(?:fixup|squash|amend)! "),
)
SCISSORS = "# ------------------------ >8 ------------------------"
MAX_HEADER = 100


def clean(message: str) -> str:
    """Quita los comentarios de git y el diff que añade ``git commit --verbose``."""
    lines: list[str] = []
    for line in message.splitlines():
        if line.startswith(SCISSORS):
            break
        if not line.startswith("#"):
            lines.append(line.rstrip())
    return "\n".join(lines).strip()


def change_exists(root: Path, change_id: str) -> bool:
    """El cambio está activo en ``openspec/changes/<id>`` o archivado como ``<fecha>-<id>``."""
    changes = root / "openspec" / "changes"
    if (changes / change_id).is_dir():
        return True
    archive = changes / "archive"
    archived = re.compile(rf"^\d{{4}}-\d{{2}}-\d{{2}}-{re.escape(change_id)}$")
    return archive.is_dir() and any(
        p.is_dir() and archived.match(p.name) for p in archive.iterdir()
    )


def check(message: str, branch: str | None, exists: Callable[[str], bool]) -> list[str]:
    """Devuelve la lista de errores; vacía si el mensaje es válido."""
    text = clean(message)
    if not text:
        return ["El mensaje está vacío."]
    header = text.splitlines()[0]
    if any(pattern.match(header) for pattern in EXEMPT):
        return []

    errors: list[str] = []
    if not HEADER.match(header):
        errors.append(
            "La primera línea no sigue el formato convencional «<tipo>(<ámbito>): <descripción>». "
            f"Tipos válidos: {', '.join(TYPES)}."
        )
    elif len(header) > MAX_HEADER:
        errors.append(
            f"La primera línea tiene {len(header)} caracteres; el máximo es {MAX_HEADER}."
        )

    match = BRANCH.match(branch or "")
    if match and exists(match["id"]):
        expected = match["id"]
        found = [trailer["id"] for trailer in TRAILER.finditer(text)]
        if not found:
            errors.append(
                f"Falta el trailer «OpenSpec-Change: {expected}»: la rama es de ese cambio."
            )
        elif any(change_id != expected for change_id in found):
            errors.append(
                f"El trailer nombra «{', '.join(found)}», pero la rama es del cambio «{expected}»."
            )
    return errors


def current_branch(root: Path) -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True,
        text=True,
        cwd=root,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def main(argv: list[str]) -> int:
    # prek lee la salida por una tubería: sin esto, Windows escribe en cp1252.
    reconfigure = getattr(sys.stderr, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")
    if len(argv) != 2:
        print("Uso: check_commit_msg.py <fichero-del-mensaje>", file=sys.stderr)
        return 2
    root = Path(__file__).resolve().parent.parent
    message = Path(argv[1]).read_text(encoding="utf-8")
    errors = check(message, current_branch(root), lambda change_id: change_exists(root, change_id))
    for error in errors:
        print(f"commit-msg: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv))
