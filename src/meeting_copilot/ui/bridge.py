"""Puentes entre la sesión o el resumen y la interfaz: cada aviso se convierte en una señal de Qt.

La sesión y el resumen llaman desde sus hilos de trabajo y desde los de las fuentes. Emitir una
señal es seguro desde cualquier hilo; los widgets se conectan con conexiones en cola y se tocan
solo en el hilo de la interfaz.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from meeting_copilot.app.summary import Progress
from meeting_copilot.core.model import AudioLevel, Notice, Speaker, Utterance


class SessionBridge(QObject):
    """Puerto `SessionListener` que solo emite señales."""

    utterance = Signal(object)
    level = Signal(object)
    pending = Signal(object, float, float)
    settled = Signal(object, float)
    error = Signal(object)
    warning = Signal(object)

    def on_utterance(self, utterance: Utterance) -> None:
        self.utterance.emit(utterance)

    def on_level(self, level: AudioLevel) -> None:
        self.level.emit(level)

    def on_pending(self, speaker: Speaker, start: float, duration: float) -> None:
        self.pending.emit(speaker, start, duration)

    def on_settled(self, speaker: Speaker, start: float) -> None:
        self.settled.emit(speaker, start)

    def on_error(self, notice: Notice) -> None:
        self.error.emit(notice)

    def on_warning(self, notice: Notice) -> None:
        self.warning.emit(notice)


class SummaryBridge(QObject):
    """Puerto `SummaryListener` que solo emite señales: el resumen llama desde su propio hilo."""

    progress = Signal(object)
    text = Signal(str)
    done = Signal(str)
    failed = Signal(object)

    def on_summary_progress(self, progress: Progress) -> None:
        self.progress.emit(progress)

    def on_summary_text(self, text: str) -> None:
        self.text.emit(text)

    def on_summary_done(self, summary: str) -> None:
        self.done.emit(summary)

    def on_summary_failed(self, notice: Notice) -> None:
        self.failed.emit(notice)
