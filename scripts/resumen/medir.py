"""Mide un modelo de Ollama resumiendo las reuniones de prueba (tarea 1 del cambio `resumen`).

    uv run --frozen python -m scripts.resumen.medir --modelo qwen3.5:4b --salida <carpeta>

Resume cada reunión de `tests/resumen/` con el mismo caso de uso que el panel (`Summarizer`) y el
adaptador de Ollama, y da una fila por reunión: partes, tokens leídos y escritos, velocidad al leer
y al escribir, cuándo sale el primer texto, el tiempo total, la carga del modelo y su memoria.

Los resúmenes solo se escriben si se pide `--salida`, para puntuarlos a mano con los `.toml` de al
lado. Nada del texto sale por pantalla ni en los logs: solo números.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from meeting_copilot.adapters.llm.ollama import PORT, Memory, OllamaGenerator, RequestStats
from meeting_copilot.adapters.storage.markdown_archive import parse
from meeting_copilot.app.summary import Labels, Progress, Summarizer
from meeting_copilot.core.model import EngineInfo, Notice, Transcript
from meeting_copilot.ui.i18n import LANGUAGES
from meeting_copilot.ui.i18n.notices import render

FOLDER = Path(__file__).resolve().parents[2] / "tests" / "resumen"
MEETINGS = ("corta", "media", "larga")
WAIT_S = 3 * 3600.0
"""Una hora de reunión en la CPU puede tardar decenas de minutos; más que esto es un cuelgue."""
GB = 1024**3


def plain(notice: Notice) -> str:
    """El aviso en español, como lo vería el panel."""
    return render(LANGUAGES["es"], notice)


class Listener:
    """Sigue el resumen: cuándo sale el primer texto y cómo termina. No guarda los trozos."""

    def __init__(self) -> None:
        self.begin = time.monotonic()
        self.first_text_s: float | None = None
        self.parts = 1
        self.summary = ""
        self.failure: Notice | None = None
        self.finished = threading.Event()

    def on_summary_progress(self, progress: Progress) -> None:
        self.parts = progress.parts

    def on_summary_text(self, text: str) -> None:
        if self.first_text_s is None and text.strip():
            self.first_text_s = time.monotonic() - self.begin

    def on_summary_done(self, summary: str) -> None:
        self.summary = summary
        self.finished.set()

    def on_summary_failed(self, notice: Notice) -> None:
        self.failure = notice
        self.finished.set()


@dataclass(frozen=True, slots=True)
class Row:
    meeting: str
    minutes: int
    parts: int
    stats: tuple[RequestStats, ...]
    first_text_s: float | None
    total_s: float
    memory: Memory | None
    failure: str = ""

    @property
    def prompt_tokens(self) -> int:
        return sum(s.prompt_tokens for s in self.stats)

    @property
    def output_tokens(self) -> int:
        return sum(s.output_tokens for s in self.stats)

    @property
    def read_speed(self) -> float:
        seconds = sum(s.prompt_s for s in self.stats)
        return self.prompt_tokens / seconds if seconds else 0.0

    @property
    def write_speed(self) -> float:
        seconds = sum(s.output_s for s in self.stats)
        return self.output_tokens / seconds if seconds else 0.0

    @property
    def load_s(self) -> float:
        return sum(s.load_s for s in self.stats)


def transcript_of(path: Path) -> tuple[Transcript, int]:
    meeting = parse(path.read_text(encoding="utf-8"), path)
    transcript = Transcript()
    for utterance in meeting.utterances:
        transcript.add(utterance)
    return transcript, round(meeting.duration_s / 60)


def measure(generator: OllamaGenerator, name: str, path: Path, output: Path | None) -> Row:
    transcript, minutes = transcript_of(path)
    generator.stats.clear()
    listener = Listener()
    summarizer = Summarizer(generator, listener)
    summarizer.start(transcript, Labels("Yo", "Otros"))
    if not listener.finished.wait(WAIT_S):
        summarizer.cancel()
        summarizer.wait(5)
        return Row(name, minutes, listener.parts, (), None, WAIT_S, None, "se pasó de tiempo")
    summarizer.wait(5)
    total = time.monotonic() - listener.begin
    failure = "" if listener.failure is None else plain(listener.failure)
    if output is not None and listener.summary:
        output.mkdir(parents=True, exist_ok=True)
        target = output / f"{safe(generator.model)}-{name}.md"
        target.write_text(listener.summary + "\n", encoding="utf-8", newline="\n")
    return Row(
        name,
        minutes,
        listener.parts,
        tuple(generator.stats),
        listener.first_text_s,
        total,
        generator.memory(),
        failure,
    )


def safe(model: str) -> str:
    """El nombre del modelo, apto para un fichero: `qwen3.5:4b` → `qwen3.5-4b`."""
    return "".join(c if c.isalnum() or c in ".-" else "-" for c in model)


def number(value: float, decimals: int = 1) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")


HEADER = (
    "| Reunión | Min | Partes | Tokens leídos | Lee (tok/s) | Tokens escritos | Escribe (tok/s) "
    "| Primer texto (s) | Total (s) | Carga (s) | Memoria (GB) | Fallo |"
)


def format_row(row: Row) -> str:
    memory = (
        f"{number(row.memory.total_bytes / GB)} ({number(row.memory.vram_bytes / GB)} en gráfica)"
        if row.memory is not None
        else "?"
    )
    first = number(row.first_text_s) if row.first_text_s is not None else "-"
    cells = [
        row.meeting,
        str(row.minutes),
        str(row.parts),
        str(row.prompt_tokens),
        number(row.read_speed),
        str(row.output_tokens),
        number(row.write_speed),
        first,
        number(row.total_s),
        number(row.load_s),
        memory,
        row.failure or "-",
    ]
    return "| " + " | ".join(cells) + " |"


def table(model: str, rows: Sequence[Row]) -> str:
    separator = "|" + "---|" * 12
    return "\n".join([f"Modelo: {model}", "", HEADER, separator, *map(format_row, rows)])


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="medir", description="Mide un modelo de Ollama resumiendo las reuniones de prueba."
    )
    parser.add_argument("--modelo", required=True, help="nombre en Ollama, p. ej. qwen3.5:4b")
    parser.add_argument(
        "--reuniones",
        nargs="+",
        default=list(MEETINGS),
        help=f"reuniones de {FOLDER.name}/ (por defecto, todas)",
    )
    parser.add_argument("--salida", type=Path, help="carpeta donde dejar los resúmenes")
    parser.add_argument("--carpeta", type=Path, default=FOLDER, help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=PORT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    model = str(args.modelo)
    folder = Path(args.carpeta)
    generator = OllamaGenerator(model, EngineInfo(name=model, license="?"), port=int(args.port))
    reason = generator.availability()
    if reason is not None:
        print(f"No se puede medir «{model}»: {plain(reason)}", file=sys.stderr)
        return 1
    missing = [name for name in args.reuniones if not (folder / f"{name}.md").is_file()]
    if missing:
        print(f"No están estas reuniones en {folder}: {', '.join(missing)}", file=sys.stderr)
        return 1
    rows: list[Row] = []
    for name in args.reuniones:
        print(f"Resumiendo «{name}»…", file=sys.stderr, flush=True)
        rows.append(measure(generator, name, folder / f"{name}.md", args.salida))
    print(table(model, rows))
    return 1 if any(row.failure for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
