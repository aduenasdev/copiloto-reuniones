"""Puente entre la sesión y la interfaz: cada aviso se convierte en una señal de Qt.

La sesión llama desde su hilo de trabajo y desde los de las fuentes. Emitir una señal es seguro
desde cualquier hilo; los widgets se conectan con conexiones en cola y se tocan solo en el hilo de
la interfaz.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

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
