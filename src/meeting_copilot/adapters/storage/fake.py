"""Archivo falso de reuniones: en memoria, sin tocar el disco. Para pruebas y para el panel."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from meeting_copilot.core.errors import MeetingFormatError
from meeting_copilot.core.model import Meeting, MeetingSummary


class InMemoryArchive:
    """Puerto `MeetingArchive` en un diccionario. `broken` son ficheros que «no se pueden leer»."""

    def __init__(self) -> None:
        self.meetings: dict[Path, Meeting] = {}
        self.broken: set[Path] = set()
        self._count = 0

    def save(self, meeting: Meeting, folder: Path) -> Path:
        if meeting.path is not None:
            target = meeting.path
        else:
            self._count += 1
            target = folder / f"reunion-{self._count}.md"
        self.meetings[target] = replace(meeting, path=target)
        return target

    def summaries(self, folder: Path) -> list[MeetingSummary]:
        found = [
            MeetingSummary(p, m.title, m.started_at, m.duration_s, len(m.utterances))
            for p, m in self.meetings.items()
            if p.parent == folder
        ]
        found.sort(key=lambda s: (s.started_at, s.path.name), reverse=True)
        return found + [MeetingSummary(p) for p in sorted(self.broken) if p.parent == folder]

    def load(self, path: Path) -> Meeting:
        if path in self.broken:
            msg = "El fichero no empieza con una cabecera."
            raise MeetingFormatError(msg)
        try:
            return self.meetings[path]
        except KeyError:
            raise FileNotFoundError(path) from None

    def delete(self, path: Path) -> None:
        if self.meetings.pop(path, None) is None and path not in self.broken:
            raise FileNotFoundError(path)
        self.broken.discard(path)
