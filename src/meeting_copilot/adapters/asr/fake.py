"""Motor de voz falso: devuelve textos fijos. Para pruebas, sin modelo."""

from __future__ import annotations

from collections.abc import Sequence

from meeting_copilot.core.model import SAMPLE_RATE, EngineInfo, SpeechSegment


class FakeSpeechRecognizer:
    """Devuelve `texts` en orden, y después cadenas vacías. Sin `texts`, describe el trozo."""

    def __init__(self, texts: Sequence[str] | None = None) -> None:
        self._texts = list(texts) if texts is not None else None

    def info(self) -> EngineInfo:
        return EngineInfo(name="Falso", license="MIT", languages=("es",))

    def transcribe(self, segment: SpeechSegment) -> str:
        if self._texts is None:
            return f"voz de {len(segment.samples) / SAMPLE_RATE:.1f} s"
        return self._texts.pop(0) if self._texts else ""
