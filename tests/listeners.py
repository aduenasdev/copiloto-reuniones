"""Quien escucha una sesión, para las pruebas: apunta todo lo que le llega y en qué orden."""

from __future__ import annotations

from meeting_copilot.core.model import AudioLevel, Notice, Speaker, Utterance


class Recorder:
    def __init__(self) -> None:
        self.utterances: list[Utterance] = []
        self.levels: list[AudioLevel] = []
        self.errors: list[Notice] = []
        self.warnings: list[Notice] = []
        self.events: list[str] = []
        """Orden de los avisos de voz: `pending`, `utterance`, `error` y `settled`."""

    def on_utterance(self, utterance: Utterance) -> None:
        self.utterances.append(utterance)
        self.events.append("utterance")

    def on_level(self, level: AudioLevel) -> None:
        self.levels.append(level)

    def on_pending(self, speaker: Speaker, start: float, duration: float) -> None:
        self.events.append("pending")

    def on_settled(self, speaker: Speaker, start: float) -> None:
        self.events.append("settled")

    def on_error(self, notice: Notice) -> None:
        self.errors.append(notice)
        self.events.append("error")

    def on_warning(self, notice: Notice) -> None:
        self.warnings.append(notice)
