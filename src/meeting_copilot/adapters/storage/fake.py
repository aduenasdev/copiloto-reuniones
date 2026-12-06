"""Guardado falso: se queda la transcripción en memoria. Para pruebas, sin tocar el disco."""

from __future__ import annotations

from pathlib import Path

from meeting_copilot.core.model import Transcript, Utterance


class InMemoryTranscriptSink:
    """Guarda una copia de las frases por destino."""

    def __init__(self) -> None:
        self.saved: dict[Path, tuple[Utterance, ...]] = {}

    def save(self, transcript: Transcript, destination: Path) -> None:
        self.saved[destination] = transcript.utterances
