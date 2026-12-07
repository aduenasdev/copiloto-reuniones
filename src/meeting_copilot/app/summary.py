"""Resumen de la reunión al parar, con el modelo de texto local (spec `resumen`).

`Summarizer` trabaja en su propio hilo y avisa a quien escucha a medida que avanza. Si la
transcripción no cabe en una petición, la parte por frases, resume cada parte y junta los resúmenes.

Las instrucciones al modelo no son interfaz: van en español y piden responder en el idioma en que se
habló. Los logs dicen cuántas partes y cuánto tardó, nunca el texto.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from meeting_copilot.core.model import (
    ChatMessage,
    Notice,
    NoticeCode,
    Role,
    Speaker,
    Transcript,
    Utterance,
)
from meeting_copilot.core.ports import TextGenerator

logger = logging.getLogger(__name__)

CHARS_PER_TOKEN = 3.5
"""Estimación prudente para el español: sobra contexto antes que faltar."""
SINGLE_TOKENS = 12_000
"""Hasta aquí, transcripción e instrucciones van en una sola petición (contexto de 16K)."""
PART_TOKENS = 10_000
"""Tamaño de cada parte cuando no cabe de una vez."""

SECTIONS = """Escribe un resumen en Markdown con exactamente estos tres apartados, en este orden:

### Decisiones
### Tareas
### Temas

Cada apartado es una lista de viñetas. En Tareas, di quién se encarga si se dijo. Si un apartado no
tiene nada, escribe una sola viñeta con «Ninguna» o «Ninguno». Escribe en el idioma en que se habló
en la reunión y traduce los títulos si no es español. Incluye solo lo que se dijo: no inventes
decisiones, tareas, nombres ni fechas. Sé breve. No escribas nada antes ni después de los tres
apartados."""

INSTRUCTIONS = """Eres un asistente que resume reuniones. Recibes la transcripción automática de una
reunión: cada línea lleva la hora, quién habla y lo que dijo. «{me}» es la persona que usa esta
herramienta; «{others}» son las demás personas, sin distinguir entre ellas. La transcripción puede
tener errores de reconocimiento.

{sections}"""

PART_NOTE = "Esta es la parte {part} de {parts} de la reunión: resume solo esta parte."

JOIN_INSTRUCTIONS = """Eres un asistente que resume reuniones. Recibes, en orden, los resúmenes de
las partes de una misma reunión. Júntalos en un único resumen: une lo repetido y no añadas nada que
no esté en los resúmenes de las partes.

{sections}"""


@dataclass(frozen=True, slots=True)
class Progress:
    """Por dónde va el resumen: parte `part` de `parts`, o juntando las partes."""

    part: int
    parts: int
    joining: bool = False


class SummaryListener(Protocol):
    """Quien sigue el resumen (la interfaz). Se le llama desde el hilo del resumen."""

    def on_summary_progress(self, progress: Progress) -> None: ...

    def on_summary_text(self, text: str) -> None:
        """Un trozo más del resumen final, a medida que se escribe."""
        ...

    def on_summary_done(self, summary: str) -> None: ...

    def on_summary_failed(self, notice: Notice) -> None: ...


@dataclass(frozen=True, slots=True)
class Labels:
    """Cómo se llama a cada hablante en la transcripción que lee el modelo."""

    me: str
    others: str


def estimate_tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 1


def transcript_lines(utterances: Sequence[Utterance], labels: Labels) -> list[str]:
    """Una línea por frase: `[hh:mm:ss] Yo: texto`, con la hora desde el principio."""
    names = {Speaker.YO: labels.me, Speaker.OTROS: labels.others}
    lines: list[str] = []
    for utterance in utterances:
        total = max(int(utterance.start), 0)
        when = f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"
        text = " ".join(utterance.text.split())
        lines.append(f"[{when}] {names[utterance.speaker]}: {text}")
    return lines


def split_parts(lines: Sequence[str], budget: int = PART_TOKENS) -> list[list[str]]:
    """Las líneas en partes de `budget` tokens estimados como mucho, sin partir ninguna frase.

    Una frase que sola pasa del límite va en su propia parte.
    """
    parts: list[list[str]] = []
    current: list[str] = []
    used = 0
    for line in lines:
        cost = estimate_tokens(line)
        if current and used + cost > budget:
            parts.append(current)
            current, used = [], 0
        current.append(line)
        used += cost
    if current:
        parts.append(current)
    return parts


class Cancelled(Exception):  # noqa: N818 - no es un error: alguien pidió parar
    """El resumen se canceló."""


class EmptySummary(Exception):  # noqa: N818 - su nombre es lo que ve el usuario en el aviso
    """El modelo respondió sin texto."""


class Summarizer:
    """Resume una transcripción en su propio hilo. Uno por resumen."""

    def __init__(
        self,
        generator: TextGenerator,
        listener: SummaryListener,
        *,
        single_tokens: int = SINGLE_TOKENS,
        part_tokens: int = PART_TOKENS,
    ) -> None:
        self._generator = generator
        self._listener = listener
        self._single_tokens = single_tokens
        self._part_tokens = part_tokens
        self._cancelled = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def model(self) -> str:
        return self._generator.info().name

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, transcript: Transcript, labels: Labels) -> None:
        lines = transcript_lines(transcript.utterances, labels)
        self._thread = threading.Thread(
            target=self._run, args=(lines, labels), name="resumen", daemon=True
        )
        self._thread.start()

    def cancel(self) -> None:
        """Para el resumen: ya no avisa a nadie, y el modelo corta la respuesta en curso, así que
        el hilo termina aunque el modelo esté aún leyendo la transcripción."""
        self._cancelled.set()
        try:
            self._generator.abort()
        except Exception as exc:  # cortar es lo último que hace: no debe tumbar la interfaz
            logger.warning("No se pudo cortar el modelo de texto: %s", type(exc).__name__)

    def wait(self, timeout: float | None = None) -> None:
        """Para las pruebas y para salir: espera a que el hilo termine."""
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self, lines: list[str], labels: Labels) -> None:
        begin = time.monotonic()
        try:
            summary = self._check(self._summarize(lines, labels))
        except Cancelled:
            logger.info("Resumen cancelado")
            return
        except Exception as exc:  # cualquier fallo del modelo: se avisa y la reunión sigue intacta
            if self._cancelled.is_set():  # la respuesta cortada al cancelar no es un fallo
                logger.info("Resumen cancelado")
                return
            # Solo el tipo: el mensaje podría llevar texto de la reunión.
            kind = type(exc).__name__
            logger.warning("Falló el resumen: %s", kind)
            notice = Notice(NoticeCode.SUMMARY_FAILED, {"error": kind})
            self._notify(lambda: self._listener.on_summary_failed(notice))
            return
        logger.info("Resumen hecho en %.1f s", time.monotonic() - begin)
        self._notify(lambda: self._listener.on_summary_done(summary))

    def _summarize(self, lines: list[str], labels: Labels) -> str:
        instructions = INSTRUCTIONS.format(me=labels.me, others=labels.others, sections=SECTIONS)
        text = "\n".join(lines)
        if estimate_tokens(instructions) + estimate_tokens(text) <= self._single_tokens:
            self._notify(lambda: self._listener.on_summary_progress(Progress(1, 1)))
            return self._ask(instructions, text, live=True)
        parts = split_parts(lines, self._part_tokens)
        logger.info("Resumen por partes: %d", len(parts))
        partials: list[str] = []
        for number, part in enumerate(parts, start=1):
            progress = Progress(number, len(parts))
            self._notify(lambda p=progress: self._listener.on_summary_progress(p))
            note = PART_NOTE.format(part=number, parts=len(parts))
            partials.append(self._ask(f"{instructions}\n\n{note}", "\n".join(part), live=False))
        self._notify(
            lambda: self._listener.on_summary_progress(
                Progress(len(parts), len(parts), joining=True)
            )
        )
        joined = "\n\n".join(
            f"Parte {number}:\n{partial}" for number, partial in enumerate(partials, start=1)
        )
        return self._ask(JOIN_INSTRUCTIONS.format(sections=SECTIONS), joined, live=True)

    def _check(self, summary: str) -> str:
        if not summary:
            raise EmptySummary
        return summary

    def _ask(self, instructions: str, content: str, *, live: bool) -> str:
        messages = [ChatMessage(Role.SYSTEM, instructions), ChatMessage(Role.USER, content)]
        pieces: list[str] = []
        stream = self._generator.stream(messages)
        try:
            for piece in stream:
                if self._cancelled.is_set():
                    raise Cancelled
                pieces.append(piece)
                if live:
                    self._notify(lambda p=piece: self._listener.on_summary_text(p))
        finally:
            stream.close()
        if self._cancelled.is_set():
            raise Cancelled
        return "".join(pieces).strip()

    def _notify(self, call: Callable[[], None]) -> None:
        if self._cancelled.is_set():
            return
        try:
            call()
        except Exception:  # quien escucha no debe tumbar el resumen
            logger.exception("Falló quien sigue el resumen")
