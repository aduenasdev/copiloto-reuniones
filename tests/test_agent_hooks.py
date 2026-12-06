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


@pytest.mark.parametrize(
    ("tool", "fields"),
    [
        ("Write", {"file_path": "a.py", "content": f"TOKEN = '{FAKE_TOKEN}'"}),
        ("Edit", {"file_path": "a.py", "old_string": "x", "new_string": FAKE_TOKEN}),
        ("MultiEdit", {"file_path": "a.py", "edits": [{"new_string": FAKE_TOKEN}, "basura"]}),
        ("NotebookEdit", {"notebook_path": "a.ipynb", "new_source": FAKE_TOKEN}),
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
        ("Read", {"file_path": "D:/develop/claves-fuera-repos/groq.env"}),
        ("Grep", {"pattern": "KEY", "path": "D:\\develop\\Claves-Fuera-Repos"}),
        ("Glob", {"pattern": "**/claves-fuera-repos/*.env"}),
        ("Bash", {"command": "type D:\\develop\\claves-fuera-repos\\groq.env"}),
        ("Write", {"file_path": "D:/develop/claves-fuera-repos/nuevo.env", "content": "x"}),
    ],
)
def test_carpeta_de_claves_bloqueada(tool: str, fields: dict[str, Any]) -> None:
    code, _, err = pre.main(event(tool, **fields), ROOT)
    assert code == pre.BLOCK
    assert "claves-fuera-repos" in err


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 3 --merge",
        "cd repo && gh pr merge --rebase",
        "gh repo delete aduenasdev/copiloto-reuniones --yes",
        "git push --force origin feat/x",
        "git push -f",
        "git push origin --force-with-lease=main",
        "git push origin +main",
        "git commit --no-verify -m 'feat: x'",
        "git commit -an -m 'feat: x'",
        "git push --no-verify",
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
        "git commit -m 'feat(base): algo'",
        "gh pr create --fill",
        "gh pr view 3",
        "git fetch --force-something; echo ok",
    ],
)
def test_ordenes_normales_permitidas(command: str) -> None:
    assert pre.forbidden_command(command) is None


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
    assert pre.scan_secrets("x") == "gitleaks terminó con el código 126; se bloquea por seguridad."


def test_gitleaks_que_no_arranca_bloquea(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(*_args: Any, **_kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired("gitleaks", 20)

    monkeypatch.setattr(pre.subprocess, "run", explode)
    reason = pre.scan_secrets("x")
    assert reason is not None
    assert "no pudo ejecutarse" in reason


def test_informe_ilegible_de_gitleaks_bloquea(monkeypatch: pytest.MonkeyPatch) -> None:
    def garbage(*_args: Any, **_kwargs: Any) -> Any:
        return SimpleNamespace(returncode=1, stdout="no es json", stderr="")

    monkeypatch.setattr(pre.subprocess, "run", garbage)
    reason = pre.scan_secrets("x")
    assert reason is not None
    assert "regla: ?" in reason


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
