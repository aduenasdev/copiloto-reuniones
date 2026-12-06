"""Ganchos de Claude Code: PreToolUse y Stop."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scripts.agent_hooks import pre_tool_use as pre
from scripts.agent_hooks import stop

ROOT = Path(__file__).resolve().parents[1]
# Token falso montado en ejecución para que el propio fichero no contenga un secreto.
FAKE_TOKEN = "ghp_" + "Zq3VxK8pLm2" + "Nw7RtY4sBc9" + "Hd6Jf1Gk5Ue0" + "Ai"


def event(tool: str, **tool_input: Any) -> str:
    return json.dumps({"tool_name": tool, "tool_input": tool_input})


def test_token_falso_tiene_el_formato_esperado() -> None:
    assert len(FAKE_TOKEN) == 40


# ---------------------------------------------------------------- PreToolUse


def test_escritura_limpia_pasa(tmp_path: Path) -> None:
    raw = event("Write", file_path=str(tmp_path / "a.py"), content="x = 1\n")
    assert pre.main(raw, ROOT) == (0, "", "")


# gitleaks tarda segundos en arrancar en Windows: solo dos casos lo ejecutan de verdad.
@pytest.mark.parametrize(
    ("tool", "fields"),
    [
        ("Write", {"file_path": "a.py", "content": f"TOKEN = '{FAKE_TOKEN}'"}),
        ("Bash", {"command": f"echo {FAKE_TOKEN} > fichero"}),
    ],
)
def test_secreto_bloqueado(tool: str, fields: dict[str, Any]) -> None:
    code, out, err = pre.main(event(tool, **fields), ROOT)
    assert code == pre.BLOCK
    assert out == ""
    assert "github-pat" in err
    assert FAKE_TOKEN not in err


@pytest.mark.parametrize(
    ("tool", "fields"),
    [
        ("Edit", {"file_path": "a.py", "old_string": "x", "new_string": FAKE_TOKEN}),
        ("MultiEdit", {"file_path": "a.py", "edits": [{"new_string": FAKE_TOKEN}, "basura"]}),
        ("NotebookEdit", {"notebook_path": "a.ipynb", "new_source": FAKE_TOKEN}),
        ("PowerShell", {"command": f"Write-Output {FAKE_TOKEN}"}),
        ("mcp__otra__accion", {"datos": {"lista": [FAKE_TOKEN]}}),
    ],
)
def test_cada_herramienta_entrega_su_contenido_al_buscador(
    tool: str, fields: dict[str, Any]
) -> None:
    assert FAKE_TOKEN in pre.content_to_scan(tool, fields)
    assert pre.content_to_scan("Read", {"file_path": "a.py"}) == ""


@pytest.mark.parametrize(
    ("tool", "fields"),
    [
        ("Read", {"file_path": "D:/develop/claves-fuera-repos/groq.env"}),
        ("Grep", {"pattern": "KEY", "path": "D:\\develop\\Claves-Fuera-Repos"}),
        ("Glob", {"pattern": "**/claves-fuera-repos/*.env"}),
        ("Bash", {"command": "type D:\\develop\\claves-fuera-repos\\groq.env"}),
        ("Write", {"file_path": "D:/develop/claves-fuera-repos/nuevo.env", "content": "x"}),
        ("Bash", {"command": "cat ../clav*/groq.env"}),
        ("Bash", {"command": "cd .. && ls cla*"}),
        ("Bash", {"command": "python -c \"open('claves-'+'fuera-repos/x')\""}),
        ("Read", {"file_path": "../claves-fue*/x.env"}),
        ("PowerShell", {"command": "Get-Content ..\\claves-fuera-repos\\groq.env"}),
        ("mcp__serena__read_file", {"relative_path": "../claves-fuera-repos/groq.env"}),
    ],
)
def test_carpeta_de_claves_bloqueada(tool: str, fields: dict[str, Any]) -> None:
    code, _, err = pre.main(event(tool, **fields), ROOT)
    assert code == pre.BLOCK
    assert "claves-fuera-repos" in err


@pytest.mark.parametrize("command", ["ls c*", "ls *.py", "cat docs/plan.md"])
def test_comodines_cortos_no_se_confunden_con_las_claves(command: str) -> None:
    assert not pre.touches_keys({"command": command})


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 3 --merge",
        "cd repo && gh pr merge --rebase",
        "gh -R aduenasdev/copiloto-reuniones pr merge 3",
        "gh repo delete aduenasdev/copiloto-reuniones --yes",
        "gh api -X PUT repos/a/b/pulls/3/merge",
        "gh api graphql -f query='mutation { mergePullRequest(input: {}) { clientMutationId } }'",
        "gh api --method=DELETE repos/a/b",
        "git push --force origin feat/x",
        "git push -f",
        "git push -uf origin x",
        "git push -fu",
        "git -C . push -f",
        "git -c a=b push -f",
        "git push origin --force-with-lease=main",
        "git push origin +main",
        "git push origin HEAD:+main",
        "git push --mirror",
        "git push origin :main",
        "git push origin --delete feat/x",
        "git push --no-verify",
        "git commit --no-verify -m 'feat: x'",
        "git commit -an -m 'feat: x'",
        'git commit -m "a; b" --no-verify',
        'git commit -m "a && b" -n',
        "git -c core.hooksPath=/dev/null commit -m 'feat: x'",
        "git config core.hooksPath .sin-ganchos",
        "SKIP=just-check git push",
        "env SKIP=gitleaks git commit -m 'feat: x'",
        "export SKIP=just-check",
        "setx SKIP just-check",
        "$env:SKIP = 'just-check'",
        "prek uninstall",
        "uvx prek uninstall",
        "uv run --frozen pre-commit uninstall",
        'bash -c "gh pr merge 1"',
        'powershell -NoProfile -Command "gh pr merge 1"',
        "echo $(gh pr merge 1)",
        "eval gh pr merge 1",
        "echo ok\ngit push -f",
        "git push origin main \\\n  --force",
        "git commit -m x \\\n  --no-verify",
        "git push origin main `\n  --force",
        "git commit -S -n -m x",
        "git commit --no-veri -m x",
        "git push --forc",
        "git push --mir",
        'bash -lc "git push -f"',
        'sh -ec "gh pr merge 1"',
        'powershell "git push -f"',
        "pwsh -Comm 'git push -f'",
        "powershell -EncodedCommand ZwBpAHQA",
        "cmd /c gh pr merge 1",
        "env -u FOO git push -f",
        "sudo -u x git push -f",
        "env -S 'git push -f'",
        "gh api -XDELETE repos/o/r/git/refs/heads/main",
        "C:/Program\\ Files/GitHub\\ CLI/gh.exe pr merge 2",
    ],
)
def test_ordenes_prohibidas_bloqueadas(command: str) -> None:
    code, _, err = pre.main(event("Bash", command=command), ROOT)
    assert code == pre.BLOCK
    assert "Orden prohibida" in err


@pytest.mark.parametrize(
    "command",
    [
        "git push -u origin feat/x",
        "git push -n origin feat/x",
        "git commit -m 'feat(base): algo'",
        'git commit -m "usar -n aquí"',
        "git commit -am 'feat: x'",
        "git commit -F - <<'EOF'\nfeat: algo\n\nusa -n o --no-verify y nunca pasa\nEOF",
        "git -C . status",
        "git config user.name 'Alejandro Dueñas'",
        "gh pr create --fill",
        "gh pr view 3",
        "gh api repos/a/b/pulls/3",
        "git fetch --force-something; echo ok",
        "prek install --install-hooks",
        "git commit -S -m 'feat: x'",
        "git commit -Sabcn -m 'feat: x'",
        "git push --dry-run origin feat/x",
        "git commit --mess 'usa -n'",
        "bash script.sh -c",
        "powershell -File x.ps1 -c",
        "just check",
        "echo",
    ],
)
def test_ordenes_normales_permitidas(command: str) -> None:
    assert pre.forbidden_command(command) is None


def test_orden_que_no_se_puede_analizar_usa_la_busqueda_bruta() -> None:
    assert pre.split_commands('echo "sin cerrar') is None
    assert pre.forbidden_command('git push --force "sin cerrar') == "forzar un push"
    assert pre.forbidden_command('echo "sin cerrar') is None


def test_powershell_tambien_pasa_por_el_gancho() -> None:
    code, _, err = pre.main(event("PowerShell", command="gh pr merge 3"), ROOT)
    assert code == pre.BLOCK
    assert "fusionar" in err


def test_powershell_con_ruta_de_windows_sin_comillas() -> None:
    code, _, err = pre.main(event("PowerShell", command="C:\\Git\\cmd\\git.exe push -f"), ROOT)
    assert code == pre.BLOCK
    assert "forzar" in err


def test_toda_la_carpeta_claude_pide_confirmacion() -> None:
    target = ROOT / ".claude" / "skills" / "x" / "SKILL.md"
    code, out, _ = pre.main(event("Write", file_path=str(target), content="x"), ROOT)
    assert code == 0
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "ask"


def test_herramientas_mcp_buscan_secretos_y_protegen_configuracion() -> None:
    code, _, err = pre.main(
        event("mcp__serena__create_text_file", relative_path="a.py", content=FAKE_TOKEN), ROOT
    )
    assert code == pre.BLOCK
    assert "github-pat" in err
    code, out, _ = pre.main(
        event("mcp__serena__create_text_file", relative_path="justfile", content="x"), ROOT
    )
    assert code == 0
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "ask"


@pytest.mark.parametrize(
    "command",
    [
        "echo x > justfile",
        "sed -i s/a/b/ .pre-commit-config.yaml",
        "rm .git/hooks/pre-push",
        "Set-Content -Path .claude\\settings.local.json -Value '{}'",
    ],
)
def test_orden_que_escribe_en_la_configuracion_pide_confirmacion(command: str) -> None:
    code, out, _ = pre.main(event("Bash", command=command), ROOT)
    assert code == 0
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "ask"


@pytest.mark.parametrize("command", ["cat justfile", "just check > salida.txt", "git status"])
def test_orden_que_solo_lee_la_configuracion_pasa(command: str) -> None:
    assert pre.main(event("Bash", command=command), ROOT) == (0, "", "")


def test_nombrar_la_carpeta_en_un_texto_esta_permitido(tmp_path: Path) -> None:
    raw = event(
        "Write",
        file_path=str(tmp_path / "nota.md"),
        content="Las claves van en claves-fuera-repos.",
    )
    assert pre.main(raw, ROOT) == (0, "", "")


@pytest.mark.parametrize(
    "target",
    ["justfile", "pyproject.toml", ".claude/settings.json", "scripts/agent_hooks/stop.py"],
)
def test_configuracion_de_barreras_pide_confirmacion(target: str) -> None:
    code, out, _ = pre.main(event("Edit", file_path=str(ROOT / target), new_string="x"), ROOT)
    assert code == 0
    decision = json.loads(out)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "ask"
    assert target in decision["permissionDecisionReason"]


def test_ruta_relativa_protegida_y_ruta_ajena(tmp_path: Path) -> None:
    assert pre.relative_to_project("justfile", ROOT) == "justfile"
    assert pre.relative_to_project(str(tmp_path / "x"), ROOT) is None
    assert not pre.is_protected("src/meeting_copilot/__init__.py")


def test_sin_gitleaks_se_bloquea(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(_name: str) -> None:
        return None

    monkeypatch.setattr(pre.shutil, "which", missing)
    code, _, err = pre.main(event("Bash", command="ls"), ROOT)
    assert code == pre.BLOCK
    assert "falla cerrada" in err


def test_gitleaks_que_falla_bloquea(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> Any:
        return SimpleNamespace(returncode=126, stdout="", stderr="")

    monkeypatch.setattr(pre.subprocess, "run", broken)
    assert (
        pre.scan_secrets("api_key = 1")
        == "gitleaks terminó con el código 126; se bloquea por seguridad."
    )


def test_gitleaks_que_no_arranca_bloquea(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(*_args: Any, **_kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired("gitleaks", 20)

    monkeypatch.setattr(pre.subprocess, "run", explode)
    reason = pre.scan_secrets("api_key = 1")
    assert reason is not None
    assert "no pudo ejecutarse" in reason


def test_informe_ilegible_de_gitleaks_bloquea(monkeypatch: pytest.MonkeyPatch) -> None:
    def garbage(*_args: Any, **_kwargs: Any) -> Any:
        return SimpleNamespace(returncode=1, stdout="no es json", stderr="")

    monkeypatch.setattr(pre.subprocess, "run", garbage)
    reason = pre.scan_secrets("api_key = 1")
    assert reason is not None
    assert "regla: ?" in reason


@pytest.mark.parametrize("text", ["git status", "just check", "x = 1\n", "cat docs/plan.md"])
def test_texto_sin_pistas_no_arranca_gitleaks(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("no debería arrancar gitleaks")

    monkeypatch.setattr(pre.subprocess, "run", forbidden)
    assert pre.scan_secrets(text) is None


@pytest.mark.parametrize(
    "text",
    [FAKE_TOKEN, "export API_TOKEN=abc", "password: hunter2", "una_cadena_larga_sin_espacios_xx"],
)
def test_texto_con_pistas_pasa_por_gitleaks(text: str) -> None:
    assert pre.SECRET_HINT.search(text)


@pytest.mark.parametrize("raw", ["no es json", "[1, 2]"])
def test_entrada_invalida_se_bloquea(raw: str) -> None:
    code, _, _ = pre.main(raw, ROOT)
    assert code == pre.BLOCK


def test_herramienta_sin_contenido_ni_rutas_pasa() -> None:
    assert pre.main(json.dumps({"tool_name": "Read", "tool_input": "raro"}), ROOT) == (0, "", "")


def fake_stdio(monkeypatch: pytest.MonkeyPatch, data: str) -> tuple[io.BytesIO, io.BytesIO]:
    out, err = io.BytesIO(), io.BytesIO()
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(data.encode("utf-8"))))
    monkeypatch.setattr(sys, "stdout", SimpleNamespace(buffer=out))
    monkeypatch.setattr(sys, "stderr", SimpleNamespace(buffer=err))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(ROOT))
    return out, err


def test_run_escribe_en_utf8(monkeypatch: pytest.MonkeyPatch) -> None:
    out, _ = fake_stdio(monkeypatch, event("Write", file_path=str(ROOT / "justfile"), content="ñ"))
    assert pre.run() == 0
    assert "configuración de las barreras" in out.getvalue().decode("utf-8")
    _, err = fake_stdio(monkeypatch, "no es json")
    assert pre.run() == pre.BLOCK
    assert "JSON" in err.getvalue().decode("utf-8")


def test_el_script_bloquea_de_punta_a_punta() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/agent_hooks/pre_tool_use.py")],
        input=event("Bash", command=f"echo {FAKE_TOKEN}").encode("utf-8"),
        capture_output=True,
        check=False,
    )
    assert result.returncode == pre.BLOCK
    assert "posible secreto" in result.stderr.decode("utf-8")


# ---------------------------------------------------------------- Stop


@pytest.mark.parametrize(
    ("porcelain", "expected"),
    [
        (" M src/meeting_copilot/__init__.py\n", True),
        ("?? tests/test_nuevo.py\n", True),
        ('R  docs/a.md -> "scripts/b.py"\n', True),
        (" M docs/plan.md\n?? README.md\n", False),
        (" M AGENTS.md\n", False),
        (" M pyproject.toml\n", True),
        (" M .importlinter\n", True),
        ("?? openspec/changes/x/proposal.md\n", True),
        ("", False),
    ],
)
def test_que_cambios_piden_comprobar(porcelain: str, expected: bool) -> None:
    assert stop.needs_check(porcelain) is expected


class FakeRunner:
    def __init__(self, status: tuple[int, str], check: tuple[int, str] = (0, "")) -> None:
        self.results = {"git": status, "just": check}
        self.calls: list[str] = []

    def __call__(self, command: list[str], cwd: Path) -> tuple[int, str]:
        self.calls.append(command[0])
        return self.results[command[0]]


def test_stop_con_bloqueo_previo_deja_terminar() -> None:
    runner = FakeRunner((0, " M src/x.py"))
    assert stop.main('{"stop_hook_active": true}', ROOT, runner) == (0, "")
    assert runner.calls == []


def test_stop_sin_cambios_no_comprueba() -> None:
    runner = FakeRunner((0, " M docs/plan.md"))
    assert stop.main("{}", ROOT, runner) == (0, "")
    assert runner.calls == ["git"]


def test_stop_con_cambios_y_comprobacion_verde() -> None:
    runner = FakeRunner((0, " M src/x.py"), (0, "todo bien"))
    assert stop.main("", ROOT, runner) == (0, "")
    assert runner.calls == ["git", "just"]


def test_stop_con_comprobacion_roja_bloquea_con_el_final_de_la_salida() -> None:
    output = "\n".join(f"línea {n}" for n in range(100))
    runner = FakeRunner((0, " M src/x.py"), (1, output))
    code, message = stop.main("no es json", ROOT, runner)
    assert code == stop.BLOCK
    assert "línea 99" in message
    assert "línea 10\n" not in message


def test_stop_sin_estado_de_git_bloquea() -> None:
    code, message = stop.main("{}", ROOT, FakeRunner((128, "fatal: no es un repositorio")))
    assert code == stop.BLOCK
    assert "fatal" in message


def test_runner_real(tmp_path: Path) -> None:
    assert stop.default_runner(["orden-que-no-existe-xyz"], tmp_path)[0] == 127
    code, output = stop.default_runner(["git", "--version"], tmp_path)
    assert code == 0
    assert "git version" in output


def test_runner_con_tiempo_agotado(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def slow(*_args: Any, **_kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired("just", stop.CHECK_TIMEOUT)

    monkeypatch.setattr(stop.subprocess, "run", slow)
    assert stop.default_runner(["git", "status"], tmp_path)[0] == 124


def test_stop_run(monkeypatch: pytest.MonkeyPatch) -> None:
    _, err = fake_stdio(monkeypatch, '{"stop_hook_active": true}')
    assert stop.run() == 0
    assert err.getvalue() == b""

    def failing(_raw: str, _project: Path) -> tuple[int, str]:
        return stop.BLOCK, "falla ñ"

    monkeypatch.setattr(stop, "main", failing)
    _, err = fake_stdio(monkeypatch, "{}")
    assert stop.run() == stop.BLOCK
    assert err.getvalue().decode("utf-8") == "falla ñ\n"
