"""Reuniones en Markdown, una por fichero, en la carpeta de la configuración (ADR 0007).

Solo texto, y solo cuando el usuario lo pide: este módulo no se llama solo. La cabecera tiene claves
fijas en inglés (ADR 0008); el cuerpo tiene una línea por frase, `- **[hh:mm:ss] Etiqueta:** texto`,
con las etiquetas que la cabecera anota. Se lee y se escribe sin YAML: `clave: valor` por línea.

Si hay resumen (spec `resumen`), va en su apartado `## <label_summary>`, encima de las frases, que
quedan bajo `## <label_transcript>`. Sin resumen, el fichero es igual que antes.

Los logs dicen qué se hizo y en qué carpeta, nunca el título ni el texto: el nombre del fichero
lleva el título, así que tampoco sale en los logs.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import tempfile
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from meeting_copilot.core.errors import MeetingFormatError
from meeting_copilot.core.model import Meeting, MeetingSummary, Speaker, Utterance

logger = logging.getLogger(__name__)

SUFFIX = ".md"
FENCE = "---"
MAX_TITLE_IN_NAME = 80
_FORBIDDEN_IN_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_PHRASE = re.compile(r"^- \*\*\[(\d\d):(\d\d):(\d\d)\] (.+?):\*\* (.*)$")
_REQUIRED = ("title", "start", "duration_s", "label_me", "label_others")


def one_line(text: str) -> str:
    """El texto en una sola línea: cada salto de línea pasa a ser un espacio."""
    return " ".join(part.strip() for part in text.splitlines()).strip()


def file_name(meeting: Meeting) -> str:
    """`2026-12-06 10-30 Título.md`, sin los caracteres que Windows no acepta en un nombre."""
    title = _FORBIDDEN_IN_NAME.sub("", one_line(meeting.title))[:MAX_TITLE_IN_NAME]
    title = title.strip(" .")
    stamp = meeting.started_at.strftime("%Y-%m-%d %H-%M")
    return f"{stamp} {title}{SUFFIX}" if title else f"{stamp}{SUFFIX}"


def render(meeting: Meeting) -> str:
    """El Markdown de la reunión."""
    started = meeting.started_at.replace(microsecond=0)
    header = {
        "title": meeting.title,
        "start": started.isoformat(),
        "duration_s": str(meeting.duration_s),
        "microphone": meeting.microphone,
        "output": meeting.output,
        "detector": meeting.detector,
        "recognizer": meeting.recognizer,
        "phrases": str(len(meeting.utterances)),
        "language": meeting.language,
        "label_me": meeting.label_me,
        "label_others": meeting.label_others,
    }
    summary = meeting.summary.strip()
    if summary:
        header |= {
            "summary_model": meeting.summary_model,
            "label_summary": meeting.label_summary,
            "label_transcript": meeting.label_transcript,
        }
    end = started + timedelta(seconds=meeting.duration_s)
    lines = [FENCE, *(f"{key}: {one_line(value)}" for key, value in header.items()), FENCE, ""]
    lines += [f"# {one_line(meeting.title)}", "", f"{started:%Y-%m-%d %H:%M} - {end:%H:%M}", ""]
    if summary:
        lines += [f"## {one_line(meeting.label_summary)}", "", *summary.splitlines(), ""]
        lines += [f"## {one_line(meeting.label_transcript)}", ""]
    labels = {Speaker.YO: one_line(meeting.label_me), Speaker.OTROS: one_line(meeting.label_others)}
    for utterance in meeting.utterances:
        when = started + timedelta(seconds=int(utterance.start))
        text = one_line(utterance.text)
        lines.append(f"- **[{when:%H:%M:%S}] {labels[utterance.speaker]}:** {text}")
    return "\n".join(lines) + "\n"


def _header(lines: list[str]) -> tuple[dict[str, str], int]:
    """Las claves de la cabecera y la línea donde empieza el cuerpo."""
    if not lines or lines[0].strip() != FENCE:
        msg = "El fichero no empieza con una cabecera."
        raise MeetingFormatError(msg)
    values: dict[str, str] = {}
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == FENCE:
            missing = [key for key in _REQUIRED if key not in values]
            if missing:
                msg = f"A la cabecera le faltan claves: {', '.join(missing)}."
                raise MeetingFormatError(msg)
            return values, index + 1
        key, sep, value = line.partition(":")
        if sep:
            values[key.strip()] = value.strip()
    msg = "La cabecera no termina."
    raise MeetingFormatError(msg)


def _start(values: dict[str, str]) -> datetime:
    try:
        started = datetime.fromisoformat(values["start"])
    except ValueError:
        msg = "La hora de inicio no es una fecha ISO."
        raise MeetingFormatError(msg) from None
    if started.tzinfo is None:
        msg = "La hora de inicio no tiene zona horaria."
        raise MeetingFormatError(msg)
    return started


def _int(values: dict[str, str], key: str) -> int:
    try:
        return int(values.get(key, "0"))
    except ValueError:
        msg = f"«{key}» no es un número entero."
        raise MeetingFormatError(msg) from None


def _utterances(body: list[str], started: datetime, labels: dict[str, Speaker]) -> list[Utterance]:
    """Frases del cuerpo. La hora de reloj vuelve a segundos desde el inicio; pasa de medianoche."""
    found: list[Utterance] = []
    day = timedelta()
    previous = started
    for line in body:
        match = _PHRASE.match(line)
        if match is None or match[4] not in labels:
            continue
        hour, minute, second = int(match[1]), int(match[2]), int(match[3])
        if hour > 23 or minute > 59 or second > 59:
            msg = "Una frase tiene una hora imposible."
            raise MeetingFormatError(msg)
        when = started.replace(hour=hour, minute=minute, second=second) + day
        while when < previous:  # la reunión pasó de medianoche
            day += timedelta(days=1)
            when += timedelta(days=1)
        previous = when
        offset = (when - started).total_seconds()
        found.append(Utterance(labels[match[4]], match[5].strip(), offset, offset))
    return found


def _split_summary(values: dict[str, str], body: list[str]) -> tuple[str, list[str]]:
    """El resumen y las líneas de las frases. Sin resumen, todo el cuerpo son frases.

    Las frases empiezan tras el último `## <label_transcript>`: ninguna frase empieza por `##`, y
    así un resumen que nombre ese apartado no corta nada.
    """
    summary_head = f"## {values.get('label_summary', '')}"
    transcript_head = f"## {values.get('label_transcript', '')}"
    if "label_summary" not in values or summary_head not in body or transcript_head not in body:
        return "", body
    first = body.index(summary_head)
    last = len(body) - 1 - body[::-1].index(transcript_head)
    if last <= first:
        return "", body
    return "\n".join(body[first + 1 : last]).strip(), body[last + 1 :]


def parse(text: str, path: Path | None = None) -> Meeting:
    """La reunión de un Markdown escrito por `render`. Lanza `MeetingFormatError` si no lo es."""
    lines = text.splitlines()
    values, body = _header(lines)
    summary, phrases = _split_summary(values, lines[body:])
    started = _start(values)
    labels = {values["label_me"]: Speaker.YO, values["label_others"]: Speaker.OTROS}
    if len(labels) < 2:
        msg = "Las etiquetas de los dos hablantes son iguales."
        raise MeetingFormatError(msg)
    return Meeting(
        title=values["title"],
        started_at=started,
        duration_s=_int(values, "duration_s"),
        microphone=values.get("microphone", ""),
        output=values.get("output", ""),
        detector=values.get("detector", ""),
        recognizer=values.get("recognizer", ""),
        utterances=tuple(_utterances(phrases, started, labels)),
        language=values.get("language", ""),
        label_me=values["label_me"],
        label_others=values["label_others"],
        path=path,
        summary=summary,
        summary_model=values.get("summary_model", "") if summary else "",
        label_summary=values.get("label_summary", "") if summary else "",
        label_transcript=values.get("label_transcript", "") if summary else "",
    )


def _summary(path: Path) -> MeetingSummary:
    try:
        values, _ = _header(path.read_text(encoding="utf-8").splitlines())
        return MeetingSummary(
            path,
            values["title"],
            _start(values),
            _int(values, "duration_s"),
            _int(values, "phrases"),
        )
    except (OSError, UnicodeDecodeError, MeetingFormatError) as exc:
        logger.info("Un fichero de reuniones no se puede leer: %s", type(exc).__name__)
        return MeetingSummary(path)


def _write_atomic(target: Path, content: str) -> None:
    """Escribe en un temporal de la misma carpeta y lo renombra: nunca deja un fichero a medias."""
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        Path(temporary).replace(target)
    except BaseException:
        with contextlib.suppress(OSError):
            Path(temporary).unlink()
        raise


class MarkdownArchive:
    """Puerto `MeetingArchive` con un Markdown por reunión."""

    def save(self, meeting: Meeting, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        target = meeting.path if meeting.path is not None else self._free_name(meeting, folder)
        _write_atomic(target, render(replace(meeting, path=target)))
        logger.info("Reunión guardada en %s", target.parent)
        return target

    def summaries(self, folder: Path) -> list[MeetingSummary]:
        if not folder.is_dir():
            return []
        found = [_summary(path) for path in folder.glob(f"*{SUFFIX}") if path.is_file()]
        readable = [s for s in found if s.readable]
        readable.sort(key=lambda s: (s.started_at, s.path.name), reverse=True)
        unreadable = sorted((s for s in found if not s.readable), key=lambda s: s.path.name)
        return [*readable, *unreadable]

    def load(self, path: Path) -> Meeting:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            msg = "El fichero no está en UTF-8."
            raise MeetingFormatError(msg) from None
        logger.info("Reunión leída de %s", path.parent)
        return parse(text, path)

    def delete(self, path: Path) -> None:
        path.unlink()
        logger.info("Reunión borrada de %s", path.parent)

    @staticmethod
    def _free_name(meeting: Meeting, folder: Path) -> Path:
        """El nombre de la reunión; si ya existe otro fichero así, con « (2)», « (3)»…"""
        target = folder / file_name(meeting)
        number = 2
        while target.exists():
            target = folder / f"{Path(file_name(meeting)).stem} ({number}){SUFFIX}"
            number += 1
        return target
