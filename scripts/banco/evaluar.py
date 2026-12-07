"""Evalúa un detector y un motor de voz con el banco de audio.

Uso: `just banco --vad fake --asr fake`. Cada grabación pasa por la sesión en vivo con el adaptador
de WAV, como lo haría el audio de una reunión. Da el WER por tipo, las palabras inventadas en las
grabaciones sin voz, la latencia por trozo (p50 y p95) y el factor de tiempo real. Del detector, por
sí solo: trozos, el más largo, voz en las grabaciones sin voz, retraso del corte y coste de cálculo.

Con `--minutos N` repite el banco con los mismos motores hasta que pasen N minutos y da una línea
por vuelta: así se ve si el portátil se frena al calentarse. No guarda audio ni texto.
"""

from __future__ import annotations

import argparse
import hashlib
import math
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
    AudioFrame,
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


type Cut = tuple[float, float, float]
"""Un trozo del detector: inicio, fin y final del audio con el que lo entregó."""


@dataclass(slots=True)
class DetectorLog:
    """Lo que apunta `TimedDetector` en una grabación."""

    cuts: list[Cut] = field(default_factory=list[Cut])
    seconds: float = 0.0


class TimedDetector:
    """Envuelve un detector: apunta cada trozo, el audio que lo provocó y el tiempo de cálculo."""

    def __init__(self, inner: VoiceActivityDetector, log: DetectorLog) -> None:
        self._inner = inner
        self._log = log
        self._last_end = 0.0

    def feed(self, frame: AudioFrame) -> list[SpeechSegment]:
        start = time.perf_counter()
        try:
            segments = self._inner.feed(frame)
        finally:
            self._log.seconds += time.perf_counter() - start
        self._last_end = frame.end
        self._log.cuts += [(s.start, s.end, frame.end) for s in segments]
        return segments

    def flush(self) -> list[SpeechSegment]:
        start = time.perf_counter()
        try:
            segments = self._inner.flush()
        finally:
            self._log.seconds += time.perf_counter() - start
        self._log.cuts += [(s.start, s.end, max(self._last_end, s.end)) for s in segments]
        return segments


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
    cuts: tuple[Cut, ...] = ()
    vad_seconds: float = 0.0

    @property
    def wer(self) -> float:
        return jiwer.process_words(normalize(self.clip.referencia), normalize(self.hypothesis)).wer

    @property
    def invented(self) -> int:
        return len(normalize(self.hypothesis).split()) if self.clip.tipo == "sin-voz" else 0

    @property
    def longest(self) -> float | None:
        return max((end - start for start, end, _ in self.cuts), default=None)

    @property
    def speech(self) -> float:
        return sum(end - start for start, end, _ in self.cuts)

    @property
    def delays(self) -> list[float]:
        return [delivered - end for _, end, delivered in self.cuts]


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
    trozo_max: float | None = field(init=False)
    voz_sin_voz: float = field(init=False)
    retraso_p50: float | None = field(init=False)
    retraso_p95: float | None = field(init=False)
    coste: float = field(init=False)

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
        longest = [r.longest for r in self.results if r.longest is not None]
        delays = [d for r in self.results for d in r.delays]
        speech = sum(r.speech for r in self.results if r.clip.tipo == "sin-voz")
        object.__setattr__(self, "trozo_max", max(longest, default=None))
        object.__setattr__(self, "voz_sin_voz", speech)
        object.__setattr__(self, "retraso_p50", percentile(delays, 50))
        object.__setattr__(self, "retraso_p95", percentile(delays, 95))
        vad_seconds = sum(r.vad_seconds for r in self.results)
        object.__setattr__(self, "coste", vad_seconds / audio if audio else 0.0)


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
        log = DetectorLog()

        def timed_vad(log: DetectorLog = log) -> VoiceActivityDetector:
            return TimedDetector(vad_factory(), log)

        session = LiveSession([source], timed_vad, timed, listener, clock=lambda: 0.0)
        session.start()
        session.stop()
        hypothesis = " ".join(u.text for u in session.transcript.utterances)
        durations = tuple(timed.durations[before:])
        result = ClipResult(
            clip, hypothesis, durations, listener.errors, tuple(log.cuts), log.seconds
        )
        results.append(result)
    return Report(names[0], names[1], tuple(results))


def prepare(vad: str, asr: str, audio_dir: Path = AUDIO_DIR) -> Callable[[], Report]:
    """Carga los motores por nombre en `bootstrap`, una sola vez, y da una vuelta del banco.

    Lanza `ValueError` con un nombre fuera del registro y `EngineUnavailableError` si un motor
    registrado no puede cargarse.
    """
    vad_factory = pick(DETECTORS, "detector de voz", vad)
    vad_factory()  # si su modelo falta, `EngineUnavailableError` aquí y no dentro de la sesión
    recognizer = pick(RECOGNIZERS, "motor de voz", asr)()
    clips = load_manifest(audio_dir)
    return lambda: evaluate(clips, audio_dir, vad_factory, recognizer, (vad, asr))


def evaluate_by_name(vad: str, asr: str, audio_dir: Path = AUDIO_DIR) -> Report:
    """Como `evaluate`, eligiendo los motores por nombre en `bootstrap` (ver `prepare`)."""
    return prepare(vad, asr, audio_dir)()


@dataclass(frozen=True, slots=True)
class Lap:
    """Una vuelta de la medición sostenida: cuándo acabó, desde el principio, y su informe."""

    elapsed: float
    report: Report


def sustain(
    lap: Callable[[], Report],
    minutes: float,
    clock: Callable[[], float] = time.monotonic,
    on_lap: Callable[[int, Lap], None] = lambda _n, _lap: None,
) -> list[Lap]:
    """Da vueltas hasta que pasen `minutes`. Siempre al menos una."""
    begin = clock()
    laps: list[Lap] = []
    while True:
        report = lap()
        laps.append(Lap(clock() - begin, report))
        on_lap(len(laps), laps[-1])
        if laps[-1].elapsed >= minutes * 60:
            return laps


def format_lap(number: int, lap: Lap) -> str:
    return (
        f"Vuelta {number:3d}  {elapsed_text(lap.elapsed)}  tiempo real {num(lap.report.rtf, 3)}"
        f"  latencia p95 {_cell(lap.report.p95)} s  errores {lap.report.errores}"
    )


def elapsed_text(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def format_sustained(laps: Sequence[Lap]) -> str:
    first, last = laps[0], laps[-1]
    return "\n".join(
        [
            f"{len(laps)} vueltas en {elapsed_text(last.elapsed)}.",
            f"  Primera: {format_lap(1, first)}",
            f"  Última:  {format_lap(len(laps), last)}",
        ]
    )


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


@dataclass(frozen=True, slots=True)
class DetectorThresholds:
    vad: str
    trozo_max_s: float
    voz_sin_voz_max_s: float
    retraso_p95_max_s: float
    coste_max: float


DETECTOR_FIELDS = frozenset(
    {"vad", "trozo_max_s", "voz_sin_voz_max_s", "retraso_p95_max_s", "coste_max"}
)
TABLES = {"combinacion": THRESHOLD_FIELDS, "detector": DETECTOR_FIELDS}


def _entries(path: Path, table: str) -> list[dict[str, Any]]:
    """Entradas de una tabla. Una clave desconocida o que falta es un error, no una lista vacía."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    unknown = set(data) - set(TABLES)
    if unknown:
        tables = " o ".join(f"[[{t}]]" for t in TABLES)
        msg = f"{path.name}: claves desconocidas {sorted(unknown)}; se espera {tables}."
        raise ValueError(msg)
    items = data.get(table, [])
    if not isinstance(items, list):
        msg = f"{path.name}: «{table}» debe ser una lista de tablas ([[{table}]])."
        raise ValueError(msg)
    entries = cast(list[dict[str, Any]], items)
    fields = TABLES[table]
    for index, item in enumerate(entries, start=1):
        if set(item) ^ fields:
            missing = sorted(fields - set(item))
            extra = sorted(set(item) - fields)
            msg = f"{path.name}: {table} {index}: faltan {missing} y sobran {extra}."
            raise ValueError(msg)
    return entries


def load_thresholds(path: Path) -> list[Thresholds]:
    """Los umbrales de cada combinación de detector y motor de voz."""
    return [
        Thresholds(
            vad=str(item["vad"]),
            asr=str(item["asr"]),
            wer_limpio_max=float(item["wer_limpio_max"]),
            wer_dificil_max=float(item["wer_dificil_max"]),
            inventadas_max=int(item["inventadas_max"]),
            p95_max_s=float(item["p95_max_s"]),
        )
        for item in _entries(path, "combinacion")
    ]


def load_detector_thresholds(path: Path) -> list[DetectorThresholds]:
    """Los umbrales de cada detector, medido con el motor de voz falso."""
    return [
        DetectorThresholds(
            vad=str(item["vad"]),
            trozo_max_s=float(item["trozo_max_s"]),
            voz_sin_voz_max_s=float(item["voz_sin_voz_max_s"]),
            retraso_p95_max_s=float(item["retraso_p95_max_s"]),
            coste_max=float(item["coste_max"]),
        )
        for item in _entries(path, "detector")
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


PAUSES_CLIP = "pausas"
"""Grabación con dos turnos y una pausa de 1,5 s: un detector tiene que cortarla."""


def check_detector(report: Report, limits: DetectorThresholds) -> list[str]:
    """Umbrales del detector superados, pausas que no cortan y grabaciones con voz sin trozos."""
    failures: list[str] = []
    measured: list[tuple[str, float | None, float]] = [
        ("trozo más largo (s)", report.trozo_max, limits.trozo_max_s),
        ("voz en grabaciones sin voz (s)", report.voz_sin_voz, limits.voz_sin_voz_max_s),
        ("retraso del corte p95 (s)", report.retraso_p95, limits.retraso_p95_max_s),
        ("coste de cálculo", report.coste, limits.coste_max),
    ]
    for metric, value, limit in measured:
        if value is None:
            failures.append(f"{limits.vad}: {metric} sin medir (no hay trozos)")
        elif value > limit:
            failures.append(f"{limits.vad}: {metric} {num(value, 3)} > {num(limit, 3)}")
    for result in report.results:
        count = len(result.cuts)
        if result.clip.id == PAUSES_CLIP and count < 2:
            failures.append(
                f"{limits.vad}: {PAUSES_CLIP} dio {count} trozos y se esperaban al menos dos"
            )
        elif result.clip.tipo != "sin-voz" and count == 0:
            failures.append(f"{limits.vad}: {result.clip.id} no dio ningún trozo")
    if report.errores:
        failures.append(f"{limits.vad}: {report.errores} errores del detector o del motor")
    return failures


# ------------------------------------------------------------------ informe


def _cell(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else num(value, digits)


def format_report(report: Report) -> str:
    lines = [
        f"Banco de audio · detector {report.vad} · motor {report.asr}",
        "",
        f"{'grabación':<15} {'tipo':<8} {'WER':>6} {'invent.':>7} {'trozos':>6} {'más largo':>9}"
        "  transcripción",
    ]
    for r in report.results:
        wer = "—" if r.clip.tipo == "sin-voz" else num(r.wer)
        text = r.hypothesis if len(r.hypothesis) <= 50 else r.hypothesis[:49] + "…"
        longest = _cell(r.longest)
        row = f"{r.clip.id:<15} {r.clip.tipo:<8} {wer:>6} {r.invented:>7} {len(r.cuts):>6}"
        lines.append(f"{row} {longest:>9}  {text}")
    lines += [
        "",
        f"WER de voz limpia:   {_cell(report.wer_limpio)}",
        f"WER de voz difícil:  {_cell(report.wer_dificil)}",
        f"Palabras inventadas: {report.inventadas}",
        f"Latencia p50 / p95:  {_cell(report.p50, 3)} s / {_cell(report.p95, 3)} s",
        f"Tiempo real:         {num(report.rtf, 3)} (menos de 1 es más rápido que el audio)",
        f"Errores:             {report.errores}",
        "",
        f"Detector {report.vad}:",
        f"  Trozo más largo:            {_cell(report.trozo_max)} s",
        f"  Voz en grabaciones sin voz: {num(report.voz_sin_voz)} s",
        f"  Retraso del corte p50/p95:  {_cell(report.retraso_p50, 3)} s / "
        f"{_cell(report.retraso_p95, 3)} s",
        f"  Coste de cálculo:           {num(report.coste, 4)} (fracción del tiempo del audio)",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    utf8_output()
    parser = argparse.ArgumentParser(
        prog="just banco", description="Evalúa un detector y un motor de voz con el banco de audio."
    )
    parser.add_argument("--vad", default="fake", help="detector de voz (registro de bootstrap)")
    parser.add_argument("--asr", default="fake", help="motor de voz (registro de bootstrap)")
    parser.add_argument(
        "--minutos",
        type=minutes_arg,
        default=None,
        help="repite el banco durante estos minutos y da una línea por vuelta",
    )
    parser.add_argument("--audio-dir", type=Path, default=AUDIO_DIR, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        lap = prepare(args.vad, args.asr, args.audio_dir)
    except (ValueError, EngineUnavailableError) as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.minutos is not None:
        return _sustained(lap, args.minutos)
    report = lap()
    print(format_report(report))
    if report.errores:
        print(f"{report.errores} errores del detector o del motor.", file=sys.stderr)
        return 1
    return 0


def minutes_arg(text: str) -> float:
    """Minutos de la medición sostenida: un número finito y no negativo."""
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(f"«{text}» no es un número de minutos válido")
    return value


def _sustained(lap: Callable[[], Report], minutes: float) -> int:
    laps = sustain(lap, minutes, on_lap=lambda n, done: print(format_lap(n, done), flush=True))
    print(format_sustained(laps))
    errors = sum(done.report.errores for done in laps)
    if errors:
        print(f"{errors} errores del detector o del motor.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
