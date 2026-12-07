"""Modelo de texto falso: una respuesta fija, palabra a palabra. Para pruebas, sin servidor."""

from __future__ import annotations

from collections.abc import Generator, Sequence

from meeting_copilot.core.model import ChatMessage, EngineInfo


class FakeTextGenerator:
    """Entrega `reply` a trozos. `closed` cuenta las respuestas que terminaron o se cortaron."""

    def __init__(self, reply: str = "De acuerdo, lo reviso y te digo.") -> None:
        self._reply = reply
        self.closed = 0
        self.aborted = False

    def info(self) -> EngineInfo:
        return EngineInfo(name="Falso", license="MIT", languages=("es",))

    def stream(self, messages: Sequence[ChatMessage]) -> Generator[str, None, None]:
        try:
            for word in self._reply.split():
                if self.aborted:
                    return
                yield f"{word} "
        finally:
            self.closed += 1

    def abort(self) -> None:
        self.aborted = True
