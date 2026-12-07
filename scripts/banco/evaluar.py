"""Evalúa un detector y un motor de voz con el banco de audio.

Uso: `just banco --vad fake --asr fake`. Cada grabación pasa por la sesión en vivo con el adaptador
de WAV, como lo haría el audio de una reunión. Da el WER por tipo, las palabras inventadas en las
grabaciones sin voz, la latencia por trozo (p50 y p95) y el factor de tiempo real.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
import tomllib
import unicodedata
import wave
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import jiwer
import numpy as np

from meeting_copilot.adapters.audio.wav_file import WavFileSource, read_wav
from meeting_copilot.app.live_session import LiveSession
from meeting_copilot.bootstrap import DETECTORS, RECOGNIZERS, pick
from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import (
    SAMPLE_RATE,
    AudioLevel,
    EngineInfo,
    Notice,
    Speaker,
    SpeechSegment,
    Utterance,
)
from meeting_copilot.core.ports import SpeechRecognizer, VoiceActivityDetector
from scripts.banco import utf8_output

ROOT = Path(__file__).resolve().parents[2]
AUDIO_DIR = ROOT / "tests" / "audio"
MANIFEST = "banco.toml"
THRESHOLDS = "umbrales.toml"
LONG_SECONDS = 15.0


@dataclass(frozen=True, slots=True)
class Clip:
    id: str
    fichero: str
    tipo: str
    voces: tuple[str, ...]
    duracion: float
    referencia: str
    sha256: str


def load_manifest(audio_dir: Path = AUDIO_DIR) -> list[Clip]:
    data = tomllib.loads((audio_dir / MANIFEST).read_text(encoding="utf-8"))
    return [
        Clip(
            id=str(item["id"]),
            fichero=str(item["fichero"]),
            tipo=str(item["tipo"]),
            voces=tuple(str(v) for v in item["voces"]),
            duracion=float(item["duracion"]),
            referencia=str(item["referencia"]),
            sha256=str(item["sha256"]),
        )
        for item in data.get("grabacion", [])
    ]


TYPES = ("limpio", "dificil", "sin-voz")


def integrity_problems(audio_dir: Path = AUDIO_DIR) -> list[str]:
    """Lo que no cuadra entre manifiesto y WAV: formato, hash, duración, tipo y referencias."""
    clips = load_manifest(audio_dir)
    problems: list[str] = []
    for clip in clips:
        if clip.tipo not in TYPES:
            problems.append(f"{clip.id}: tipo «{clip.tipo}»; los válidos son {', '.join(TYPES)}")
        if clip.tipo == "sin-voz" and clip.referencia:
            problems.append(f"{clip.id}: una grabación sin voz no lleva referencia")
        if clip.tipo != "sin-voz" and not normalize(clip.referencia):
            problems.append(f"{clip.id}: falta la referencia")
        path = audio_dir / clip.fichero
        if not path.exists():
            problems.append(f"{clip.id}: no existe {clip.fichero}")
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != clip.sha256:
            problems.append(f"{clip.id}: el hash no coincide; regenera con `just banco-generar`")
        try:
            seconds = len(read_wav(path)) / SAMPLE_RATE
        except (ValueError, EOFError, wave.Error) as exc:
            problems.append(f"{clip.id}: {exc}")
            continue
        if abs(seconds - clip.duracion) > 0.01:
            problems.append(
                f"{clip.id}: dura {seconds:.2f} s y el manifiesto dice {clip.duracion} s"
            )
    for label, values in (("id", [c.id for c in clips]), ("fichero", [c.fichero for c in clips])):
        repeated = sorted({v for v in values if values.count(v) > 1})
        problems += [f"{value}: {label} repetido en el manifiesto" for value in repeated]
    listed = {clip.fichero for clip in clips}
    problems += [
        f"{path.name}: no está en el manifiesto"
        for path in sorted(audio_dir.glob("*.wav"))
        if path.name not in listed
    ]
    return problems


def missing_cases(clips: Sequence[Clip]) -> list[str]:
    """Casos obligatorios (spec `banco-de-audio`) que no están en el banco."""
    by_id = {clip.id: clip for clip in clips}
    single_voices = {c.voces[0] for c in clips if c.tipo == "limpio" and len(c.voces) == 1}

    def is_type(clip_id: str, tipo: str) -> bool:
        return clip_id in by_id and by_id[clip_id].tipo == tipo

    checks: list[tuple[str, bool]] = [
        ("voz limpia de dos voces distintas", len(single_voices) >= 2),
        ("dos turnos con una pausa", is_type("pausas", "limpio")),
        (
            f"discurso de más de {LONG_SECONDS:.0f} s",
            "largo" in by_id and by_id["largo"].duracion > LONG_SECONDS,
        ),
        ("silencio", is_type("silencio", "sin-voz")),
        ("solo ruido", is_type("ruido", "sin-voz")),
        ("voz con ruido", is_type("voz-con-ruido", "dificil")),
        (
            "dos voces que se pisan",
            is_type("solapado", "dificil") and len(by_id["solapado"].voces) >= 2,
        ),
        ("voz baja", is_type("voz-baja", "dificil")),
    ]
    return [name for name, ok in checks if not ok]


def normalize(text: str) -> str:
    """Minúsculas, sin puntuación (también «¿» y «¡») y con espacios unificados. Deja las tildes."""
    chars = (" " if unicodedata.category(ch).startswith("P") else ch for ch in text.lower())
    return " ".join("".join(chars).split())


class TimedRecognizer:
    """Envuelve un motor y mide cuánto tarda cada `transcribe`."""

    def __init__(self, inner: SpeechRecognizer) -> None:
        self._inner = inner
        self.durations: list[float] = []

    def info(self) -> EngineInfo:
        return self._inner.info()

    def transcribe(self, segment: SpeechSegment) -> str:
        start = time.perf_counter()
        try:
            return self._inner.transcribe(segment)
        finally:
            self.durations.append(time.perf_counter() - start)


class _ErrorCounter:
    """Quien escucha en el banco: el texto sale de la transcripción; aquí solo se cuentan errores.

    Un motor que falla en cada trozo deja la transcripción vacía, y eso pasaría por «cero palabras
    inventadas»: por eso los errores cuentan y hacen fallar la evaluación.
    """

    def __init__(self) -> None:
        self.errors = 0

    def on_utterance(self, utterance: Utterance) -> None:
        pass

    def on_level(self, level: AudioLevel) -> None:
        pass

    def on_pending(self, speaker: Speaker, start: float, duration: float) -> None:
        pass

    def on_settled(self, speaker: Speaker, start: float) -> None:
        pass

    def on_error(self, notice: Notice) -> None:
        self.errors += 1

    def on_warning(self, notice: Notice) -> None:
        pass  # el clip «silencio» es silencio absoluto a propósito: el aviso no es un fallo


@dataclass(frozen=True, slots=True)
class ClipResult:
    clip: Clip
    hypothesis: str
    durations: tuple[float, ...]
    errors: int = 0

    @property
    def wer(self) -> float:
        return jiwer.process_words(normalize(self.clip.referencia), normalize(self.hypothesis)).wer

    @property
    def invented(self) -> int:
        return len(normalize(self.hypothesis).split()) if self.clip.tipo == "sin-voz" else 0


@dataclass(frozen=True, slots=True)
class Report:
    vad: str
    asr: str
    results: tuple[ClipResult, ...]
    wer_limpio: float | None = field(init=False)
    wer_dificil: float | None = field(init=False)
    inventadas: int = field(init=False)
    p50: float | None = field(init=False)
    p95: float | None = field(init=False)
    rtf: float = field(init=False)
    errores: int = field(init=False)

    def __post_init__(self) -> None:
        durations = [d for r in self.results for d in r.durations]
        audio = sum(r.clip.duracion for r in self.results)
        object.__setattr__(self, "wer_limpio", corpus_wer(self.results, "limpio"))
        object.__setattr__(self, "wer_dificil", corpus_wer(self.results, "dificil"))
        object.__setattr__(self, "inventadas", sum(r.invented for r in self.results))
        object.__setattr__(self, "p50", percentile(durations, 50))
        object.__setattr__(self, "p95", percentile(durations, 95))
        object.__setattr__(self, "rtf", sum(durations) / audio if audio else 0.0)
        object.__setattr__(self, "errores", sum(r.errors for r in self.results))


def corpus_wer(results: Sequence[ClipResult], tipo: str) -> float | None:
    """WER juntando todas las grabaciones de un tipo: las largas pesan más."""
    chosen = [r for r in results if r.clip.tipo == tipo]
    if not chosen:
        return None
    refs = [normalize(r.clip.referencia) for r in chosen]
    hyps = [normalize(r.hypothesis) for r in chosen]
    return jiwer.process_words(refs, hyps).wer


def percentile(values: Sequence[float], q: float) -> float | None:
    return float(np.percentile(values, q)) if values else None


def evaluate(
    clips: Sequence[Clip],
    audio_dir: Path,
    vad_factory: Callable[[], VoiceActivityDetector],
    recognizer: SpeechRecognizer,
    names: tuple[str, str] = ("?", "?"),
) -> Report:
    """Pasa cada grabación por una sesión nueva. El motor es el mismo en todas: se carga una vez."""
    timed = TimedRecognizer(recognizer)
    results: list[ClipResult] = []
    for clip in clips:
        source = WavFileSource(Speaker.OTROS, audio_dir / clip.fichero)
        before = len(timed.durations)
        listener = _ErrorCounter()
        session = LiveSession([source], vad_factory, timed, listener, clock=lambda: 0.0)
        session.start()
        session.stop()
        hypothesis = " ".join(u.text for u in session.transcript.utterances)
        durations = tuple(timed.durations[before:])
        results.append(ClipResult(clip, hypothesis, durations, listener.errors))
    return Report(names[0], names[1], tuple(results))


def evaluate_by_name(vad: str, asr: str, audio_dir: Path = AUDIO_DIR) -> Report:
    """Como `evaluate`, eligiendo los motores por nombre en `bootstrap`.

    Lanza `ValueError` con un nombre fuera del registro y `EngineUnavailableError` si un motor
    registrado no puede cargarse.
    """
    vad_factory = pick(DETECTORS, "detector de voz", vad)
    recognizer = pick(RECOGNIZERS, "motor de voz", asr)()
    return evaluate(load_manifest(audio_dir), audio_dir, vad_factory, recognizer, (vad, asr))


# ------------------------------------------------------------------ umbrales


@dataclass(frozen=True, slots=True)
class Thresholds:
    vad: str
    asr: str
    wer_limpio_max: float
    wer_dificil_max: float
    inventadas_max: int
    p95_max_s: float

    @property
    def name(self) -> str:
        return f"{self.vad}+{self.asr}"


THRESHOLD_FIELDS = frozenset(
    {"vad", "asr", "wer_limpio_max", "wer_dificil_max", "inventadas_max", "p95_max_s"}
)


def load_thresholds(path: Path) -> list[Thresholds]:
    """Lee los umbrales. Una clave desconocida o que falta es un error, nunca una lista vacía."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    unknown = set(data) - {"combinacion"}
    if unknown:
        msg = f"{path.name}: claves desconocidas {sorted(unknown)}; se espera [[combinacion]]."
        raise ValueError(msg)
    items = data.get("combinacion", [])
    if not isinstance(items, list):
        msg = f"{path.name}: «combinacion» debe ser una lista de tablas ([[combinacion]])."
        raise ValueError(msg)
    entries = cast(list[dict[str, Any]], items)
    for index, item in enumerate(entries, start=1):
        if set(item) ^ THRESHOLD_FIELDS:
            missing = sorted(THRESHOLD_FIELDS - set(item))
            extra = sorted(set(item) - THRESHOLD_FIELDS)
            msg = f"{path.name}: combinación {index}: faltan {missing} y sobran {extra}."
            raise ValueError(msg)
    return [
        Thresholds(
            vad=str(item["vad"]),
            asr=str(item["asr"]),
            wer_limpio_max=float(item["wer_limpio_max"]),
            wer_dificil_max=float(item["wer_dificil_max"]),
            inventadas_max=int(item["inventadas_max"]),
            p95_max_s=float(item["p95_max_s"]),
        )
        for item in entries
    ]


def num(value: float, digits: int = 2) -> str:
    """Número con coma decimal."""
    return f"{value:.{digits}f}".replace(".", ",")


def check(report: Report, limits: Thresholds) -> list[str]:
    """Umbrales superados, cada uno con la combinación, la métrica, el valor y el umbral."""
    failures: list[str] = []
    measured: list[tuple[str, float | None, float]] = [
        ("WER de voz limpia", report.wer_limpio, limits.wer_limpio_max),
        ("WER de voz difícil", report.wer_dificil, limits.wer_dificil_max),
        ("palabras inventadas", float(report.inventadas), float(limits.inventadas_max)),
        ("latencia p95 (s)", report.p95, limits.p95_max_s),
    ]
    for metric, value, limit in measured:
        if value is None:
            failures.append(f"{limits.name}: {metric} sin medir (no hay grabaciones o trozos)")
        elif value > limit:
            failures.append(f"{limits.name}: {metric} {num(value)} > {num(limit)}")
    if report.errores:
        failures.append(f"{limits.name}: {report.errores} errores del detector o del motor")
    return failures


# ------------------------------------------------------------------ informe


def _cell(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else num(value, digits)


def format_report(report: Report) -> str:
    lines = [
        f"Banco de audio · detector {report.vad} · motor {report.asr}",
        "",
        f"{'grabación':<15} {'tipo':<8} {'WER':>6} {'invent.':>7} {'trozos':>6}  transcripción",
    ]
    for r in report.results:
        wer = "—" if r.clip.tipo == "sin-voz" else num(r.wer)
        text = r.hypothesis if len(r.hypothesis) <= 50 else r.hypothesis[:49] + "…"
        row = f"{r.clip.id:<15} {r.clip.tipo:<8} {wer:>6} {r.invented:>7} {len(r.durations):>6}"
        lines.append(f"{row}  {text}")
    lines += [
        "",
        f"WER de voz limpia:   {_cell(report.wer_limpio)}",
        f"WER de voz difícil:  {_cell(report.wer_dificil)}",
        f"Palabras inventadas: {report.inventadas}",
        f"Latencia p50 / p95:  {_cell(report.p50, 3)} s / {_cell(report.p95, 3)} s",
        f"Tiempo real:         {num(report.rtf, 3)} (menos de 1 es más rápido que el audio)",
        f"Errores:             {report.errores}",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    utf8_output()
    parser = argparse.ArgumentParser(
        prog="just banco", description="Evalúa un detector y un motor de voz con el banco de audio."
    )
    parser.add_argument("--vad", default="fake", help="detector de voz (registro de bootstrap)")
    parser.add_argument("--asr", default="fake", help="motor de voz (registro de bootstrap)")
    parser.add_argument("--audio-dir", type=Path, default=AUDIO_DIR, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        report = evaluate_by_name(args.vad, args.asr, args.audio_dir)
    except (ValueError, EngineUnavailableError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(format_report(report))
    if report.errores:
        print(f"{report.errores} errores del detector o del motor.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
