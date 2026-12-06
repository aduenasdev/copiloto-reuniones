"""La configuración de las barreras dice lo que la spec promete."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECK_STEPS = ["lint", "types", "arch", "deps", "test", "secrets", "specs"]
FAKE_TOKEN = "ghp_" + "Zq3VxK8pLm2" + "Nw7RtY4sBc9" + "Hd6Jf1Gk5Ue0" + "Ai"


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def hook_block(config: str, hook_id: str) -> str:
    """El bloque YAML de un gancho de prek, desde su ``id`` hasta el siguiente."""
    match = re.search(rf"- id: {re.escape(hook_id)}\n(.*?)(?=\n\s*- id: |\Z)", config, re.DOTALL)
    assert match, f"No está el gancho {hook_id}"
    return match.group(1)


def test_just_check_encadena_todas_las_comprobaciones() -> None:
    justfile = read("justfile")
    assert re.search(rf"^check: {' '.join(CHECK_STEPS)}$", justfile, re.MULTILINE)
    for step in CHECK_STEPS:
        assert re.search(rf"^{step}( \*args)?:", justfile, re.MULTILINE), f"Falta la receta {step}"


def test_ganchos_de_git_en_su_fase() -> None:
    config = read(".pre-commit-config.yaml")
    assert "default_install_hook_types: [pre-commit, commit-msg, pre-push]" in config
    expected = {
        "gitleaks": ("pre-commit", "gitleaks git --pre-commit --staged"),
        "ruff-format": ("pre-commit", "ruff format --check"),
        "ruff-check": ("pre-commit", "ruff check"),
        "commit-msg": ("commit-msg", "scripts/check_commit_msg.py"),
        "just-check": ("pre-push", "entry: just check"),
    }
    for hook_id, (stage, entry) in expected.items():
        block = hook_block(config, hook_id)
        assert f"stages: [{stage}]" in block, hook_id
        assert entry in block, hook_id


def test_ajustes_de_claude_code() -> None:
    settings = cast(dict[str, Any], json.loads(read(".claude/settings.json")))
    pre_tool = settings["hooks"]["PreToolUse"][0]
    assert pre_tool["matcher"] == "*"
    for event in ("PreToolUse", "Stop"):
        command = settings["hooks"][event][0]["hooks"][0]["command"]
        assert command.endswith("|| exit 2"), f"{event} debe fallar cerrado"
    deny = settings["permissions"]["deny"]
    for rule in ("Bash(gh pr merge:*)", "Bash(gh repo delete:*)", "Bash(git push --force:*)"):
        assert rule in deny


def test_commit_con_un_secreto_se_rechaza(tmp_path: Path) -> None:
    gitleaks = shutil.which("gitleaks")
    git = shutil.which("git")
    assert gitleaks, "gitleaks no está en el PATH"
    assert git, "git no está en el PATH"
    entry = re.search(
        r"entry: (gitleaks .+)", hook_block(read(".pre-commit-config.yaml"), "gitleaks")
    )
    assert entry
    subprocess.run([git, "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "config.py").write_text(f"TOKEN = '{FAKE_TOKEN}'\n", encoding="utf-8")
    subprocess.run([git, "add", "config.py"], cwd=tmp_path, check=True)
    command = [gitleaks, *entry.group(1).split()[1:]]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert "github-pat" in result.stdout + result.stderr
    assert FAKE_TOKEN not in result.stdout + result.stderr


@pytest.mark.parametrize("path", [".claude/settings.json", ".gemini/settings.json", ".mcp.json"])
def test_ficheros_json_validos(path: str) -> None:
    assert isinstance(json.loads(read(path)), dict)
