"""Script de medición del resumen (`scripts/resumen/medir.py`), con un Ollama falso en 127.0.0.1."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from tests.test_ollama import DONE, MEETING_TEXT, FakeOllama, chunk

from meeting_copilot.adapters.storage.markdown_archive import render
from meeting_copilot.core.model import Meeting, Speaker, Utterance
from scripts.resumen import medir

MODEL = "qwen3.5:4b"
SUMMARY = "### Decisiones\n- Subir el precio"
STATS = {
    "prompt_eval_count": 200,
    "prompt_eval_duration": 2_000_000_000,
    "eval_count": 30,
    "eval_duration": 3_000_000_000,
    "load_duration": 500_000_000,
    "total_duration": 5_600_000_000,
}


@pytest.fixture
def ollama() -> Iterator[FakeOllama]:
    srv = FakeOllama()
    srv.tags = {"models": [{"name": MODEL, "size": 3 * 1024**3, "size_vram": 0}]}
    srv.lines = [chunk("### Decisiones"), chunk("\n- Subir el precio"), DONE | STATS]
    srv.thread.start()
    yield srv
    srv.httpd.shutdown()
    srv.httpd.server_close()


def write_meeting(folder: Path, name: str) -> Path:
    begin = datetime(2026, 11, 16, 10, 0, tzinfo=timezone(timedelta(hours=1)))
    meeting = Meeting(
        title="Prueba",
        started_at=begin,
        duration_s=600,
        microphone="",
        output="",
        detector="",
        recognizer="",
        utterances=(
            Utterance(Speaker.OTROS, MEETING_TEXT, 5.0, 9.0),
            Utterance(Speaker.YO, "Vale, lo subimos.", 12.0, 14.0),
        ),
        language="es",
        label_me="Yo",
        label_others="Otros",
    )
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.md"
    path.write_text(render(meeting), encoding="utf-8")
    return path


def test_medir_una_reunion(
    ollama: FakeOllama,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    write_meeting(tmp_path / "reuniones", "corta")
    out = tmp_path / "salida"
    args = ["--modelo", MODEL, "--reuniones", "corta", "--salida", str(out)]
    args += ["--carpeta", str(tmp_path / "reuniones"), "--port", str(ollama.port)]
    with caplog.at_level(logging.DEBUG):
        assert medir.main(args) == 0
    printed = capsys.readouterr()
    row = next(line for line in printed.out.splitlines() if line.startswith("| corta"))
    cells = [cell.strip() for cell in row.strip("|").split("|")]
    # reunión, minutos, partes, leídos, lee, escritos, escribe, primer texto, total, carga, memoria
    assert cells[:7] == ["corta", "10", "1", "200", "100,0", "30", "10,0"]
    assert cells[9] == "0,5"
    assert cells[10] == "3,0 (0,0 en gráfica)"
    assert cells[11] == "-"
    assert (out / "qwen3.5-4b-corta.md").read_text(encoding="utf-8") == SUMMARY + "\n"
    # El texto de la reunión y el resumen no salen por pantalla ni en los logs.
    everything = printed.out + printed.err + " ".join(r.getMessage() for r in caplog.records)
    assert MEETING_TEXT not in everything
    assert "Subir el precio" not in everything
    (request,) = ollama.received
    assert MEETING_TEXT in request["messages"][1]["content"]


def test_medir_sin_salida_no_escribe_nada(ollama: FakeOllama, tmp_path: Path) -> None:
    write_meeting(tmp_path, "corta")
    args = ["--modelo", MODEL, "--reuniones", "corta"]
    args += ["--carpeta", str(tmp_path), "--port", str(ollama.port)]
    assert medir.main(args) == 0
    assert [p.name for p in tmp_path.iterdir()] == ["corta.md"]


def test_medir_modelo_que_no_esta(
    ollama: FakeOllama, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--modelo", "gemma4:e4b", "--carpeta", str(tmp_path), "--port", str(ollama.port)]
    assert medir.main(args) == 1
    assert "ollama pull gemma4:e4b" in capsys.readouterr().err


def test_medir_reunion_que_no_esta(
    ollama: FakeOllama, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--modelo", MODEL, "--reuniones", "nada", "--carpeta", str(tmp_path)]
    assert medir.main([*args, "--port", str(ollama.port)]) == 1
    assert "nada" in capsys.readouterr().err


def test_medir_fallo_del_modelo(
    ollama: FakeOllama, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ollama.lines = [chunk("### Deci")]  # corta sin `done`
    write_meeting(tmp_path, "corta")
    args = ["--modelo", MODEL, "--reuniones", "corta", "--carpeta", str(tmp_path)]
    assert medir.main([*args, "--port", str(ollama.port)]) == 1
    assert "OllamaError" in capsys.readouterr().out


def test_medir_nombres_y_numeros() -> None:
    assert medir.safe("qwen3.5:4b") == "qwen3.5-4b"
    assert medir.number(2.345) == "2,3"
    row = medir.Row("x", 1, 1, (), None, 1.0, None)
    assert (row.read_speed, row.write_speed) == (0.0, 0.0)
    assert "| - |" in medir.format_row(row)
    assert "| ? |" in medir.format_row(row)


def test_medir_reunion_que_se_pasa_de_tiempo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket  # noqa: PLC0415

    from meeting_copilot.adapters.llm.ollama import OllamaGenerator  # noqa: PLC0415
    from meeting_copilot.core.model import EngineInfo  # noqa: PLC0415

    monkeypatch.setattr(medir, "WAIT_S", 0.3)
    path = write_meeting(tmp_path, "corta")
    with socket.socket() as listener:  # acepta y no contesta nunca
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        model = OllamaGenerator(
            MODEL, EngineInfo(name=MODEL, license="?"), port=listener.getsockname()[1]
        )
        row = medir.measure(model, "corta", path, None)
    assert row.failure == "se pasó de tiempo"
    assert not model.busy  # cancelar cortó la conexión
